"""Tests for local embedded GPS extraction helpers."""

from __future__ import annotations

import inspect
import subprocess
from pathlib import Path

import pytest

from ingestion.gps.altitude_samples import AltitudeSample
from ingestion.media.gps_evidence import embedded as embedded_gps
from ingestion.media.gps_evidence import embedded_local as embedded_gps_local
from ingestion.media.gps_evidence import summary as gps_metadata_summary
from ingestion.media.gps_evidence.embedded_local import (
    extract_local_embedded_gps_metadata,
    extract_local_embedded_gps_metadata_batch,
)
from tests.support.subprocess_test_support import (
    RecordingTextCommandRunner,
    SequencedTextCommandRunner,
    TextCommandResult,
)


def test_extract_local_embedded_gps_metadata_uses_video_track_flag(tmp_path: Path) -> None:
    """Video files should use ExifTool embedded-track extraction."""

    media_path = tmp_path / "VID_20260107_120100_00_022.insv"
    media_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        returncode=1,
        stdout=f"SourceFile,GPSLatitude,GPSLongitude\n{media_path},38.5001,-122.4001\n",
        stderr="minor warning",
    )

    metadata = extract_local_embedded_gps_metadata(
        media_path,
        exiftool_cmd="exiftool",
        runner=runner,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert runner.calls[0].args[:6] == [
        "exiftool",
        "-ee",
        "-csv",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
    ]


def test_extract_local_embedded_gps_metadata_ignores_retired_env_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The packaged PATH command remains authoritative over retired environment state."""

    media_path = tmp_path / "DJI_20260325150238_0001_D.JPG"
    media_path.write_text("placeholder", encoding="utf-8")
    monkeypatch.setenv("MAP_EXIFTOOL_CMD", "retired-exiftool")
    runner = RecordingTextCommandRunner(stdout="SourceFile,GPSLatitude,GPSLongitude\n")

    extract_local_embedded_gps_metadata(media_path, runner=runner)

    assert [call.args for call in runner.calls] == [
        [
            "exiftool",
            "-csv",
            "-n",
            "-GPSLatitude",
            "-GPSLongitude",
            "-GPSAltitude",
            "-AbsoluteAltitude",
            "-RelativeAltitude",
            "-DateTimeOriginal",
            "-CreationDate",
            "-XMP:DateCreated",
            "-CreateDate",
            "-Duration",
            "-Make",
            "-Model",
            str(media_path),
        ]
    ]
    assert "MAP_EXIFTOOL_CMD" not in Path(embedded_gps_local.__file__).read_text(
        encoding="utf-8"
    )


def test_extract_local_embedded_gps_metadata_batch_maps_points_by_source(
    tmp_path: Path,
) -> None:
    """Batch ExifTool output should preserve per-file GPS points."""

    image_path = tmp_path / "DJI_20260325150238_0001_D.JPG"
    video_path = tmp_path / "DJI_20260325150240_0003_D.MP4"
    image_path.write_text("placeholder", encoding="utf-8")
    video_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        stdout=(
            "SourceFile,GPSLatitude,GPSLongitude\n"
            f"{image_path},38.5001,-122.4001\n"
            f"{video_path},38.5002,-122.4002\n"
            f"{video_path},38.5003,-122.4003\n"
        )
    )

    metadata = extract_local_embedded_gps_metadata_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=2,
        max_points=2,
        runner=runner,
    )

    assert len(runner.calls) == 1
    assert "-ee" in runner.calls[0].args
    assert metadata[str(image_path)]["points"] == [(-122.4001, 38.5001)]
    assert metadata[str(video_path)]["points"] == [(-122.4002, 38.5002)]


def test_extract_local_embedded_gps_metadata_records_camera_capture_fields(
    tmp_path: Path,
) -> None:
    """Still-image extraction should retain normalized Exif capture identity."""

    media_path = tmp_path / "DSC00147.ARW"
    media_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        stdout=(
            "SourceFile,DateTimeOriginal,CreateDate,Make,Model\n"
            f"{media_path},2026:08:06 16:12:57,2026:08:06 16:12:58,SONY,ILCE-7CR\n"
        )
    )

    metadata = extract_local_embedded_gps_metadata(media_path, runner=runner)

    assert metadata == {
        "altitude_samples": [],
        "camera_make": "SONY",
        "camera_model": "ILCE-7CR",
        "capture_datetime": "2026-08-06T16:12:57",
        "capture_datetime_source": "DateTimeOriginal",
        "points": [],
    }


def _iphone_video_metadata(tmp_path: Path, columns: str, values: str) -> dict:
    """Extract one iPhone MOV row with the given ExifTool CSV columns and values."""

    media_path = tmp_path / "IMG_1468.MOV"
    media_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        stdout=f"SourceFile,{columns}\n{media_path},{values}\n"
    )
    return extract_local_embedded_gps_metadata(media_path, runner=runner)


def test_iphone_video_uses_creation_date_with_its_offset(tmp_path: Path) -> None:
    """IMG_1468 on July 10: QuickTime CreateDate is UTC and 144 seconds after the capture."""

    metadata = _iphone_video_metadata(
        tmp_path,
        "CreateDate,CreationDate,Make,Model",
        "2026:07:10 18:40:27,2026:07:10 11:38:03-07:00,Apple,iPhone 16 Pro Max",
    )

    assert metadata["capture_datetime"] == "2026-07-10T11:38:03-07:00"
    assert metadata["capture_datetime_source"] == "CreationDate"


def test_creation_date_without_an_offset_does_not_replace_create_date(tmp_path: Path) -> None:
    """A wall-clock CreationDate gives no time zone, so CreateDate stays the capture time."""

    metadata = _iphone_video_metadata(
        tmp_path, "CreateDate,CreationDate", "2026:07:10 18:40:27,2026:07:10 11:38:03"
    )

    assert metadata["capture_datetime"] == "2026-07-10T18:40:27"
    assert metadata["capture_datetime_source"] == "CreateDate"


@pytest.mark.parametrize(
    ("date_created", "source"),
    [
        ("2026:07:10 11:38:03-07:00", "CreationDate"),
        ("2026:07:10 18:38:03.250Z", "CreationDate"),
        ("2026:07:10 11:40:27-07:00", "CreateDate"),
    ],
)
def test_creation_date_needs_an_agreeing_xmp_date_created(
    tmp_path: Path, date_created: str, source: str
) -> None:
    """An XMP DateCreated in the file must name the same second, or CreateDate stays."""

    metadata = _iphone_video_metadata(
        tmp_path,
        "CreateDate,CreationDate,DateCreated",
        f"2026:07:10 18:40:27,2026:07:10 11:38:03-07:00,{date_created}",
    )

    assert metadata["capture_datetime_source"] == source


def test_extract_local_embedded_gps_metadata_records_video_duration(tmp_path: Path) -> None:
    """Existing ExifTool inspection retains numeric duration for tiny-video flags."""

    media_path = tmp_path / "VID_20260107_120100_00_022.insv"
    media_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(stdout=f"SourceFile,Duration\n{media_path},42.5\n")

    metadata = extract_local_embedded_gps_metadata(media_path, runner=runner)

    assert metadata["duration_seconds"] == 42.5


@pytest.mark.parametrize("extension", [".arw", ".heic", ".heif", ".hif"])
def test_camera_stills_support_embedded_gps_extraction(extension: str) -> None:
    """A7CR and glasses still formats must enter the embedded metadata pass."""

    assert embedded_gps.media_supports_embedded_gps(extension)


def test_extract_local_embedded_gps_metadata_batch_downsamples_full_point_stream(
    tmp_path: Path,
) -> None:
    """Embedded metadata extraction should preserve altitude and GPS endpoints."""

    image_path = tmp_path / "DJI_20260325150238_0001_D.JPG"
    video_path = tmp_path / "DJI_20260325150240_0003_D.MP4"
    image_path.write_text("placeholder", encoding="utf-8")
    video_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        stdout=(
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude,AbsoluteAltitude,"
            "RelativeAltitude\n"
            f"{image_path},38.5001,-122.4001,91.2,101.2,31.2\n"
            f"{video_path},38.5002,-122.4002,92.2,102.2,32.2\n"
            f"{video_path},38.5003,-122.4003,93.2,103.2,33.2\n"
            f"{video_path},38.5004,-122.4004,94.2,104.2,34.2\n"
        )
    )

    metadata = extract_local_embedded_gps_metadata_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=2,
        runner=runner,
    )

    assert metadata[str(image_path)] == {
        "altitude_samples": [
            AltitudeSample(31.2, tag="RelativeAltitude", reference="relative")
        ],
        "points": [(-122.4001, 38.5001)],
    }
    assert metadata[str(video_path)] == {
        "altitude_samples": [
            AltitudeSample(32.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(33.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(34.2, tag="RelativeAltitude", reference="relative"),
        ],
        "points": [(-122.4002, 38.5002), (-122.4004, 38.5004)],
    }


def test_extract_local_embedded_gps_metadata_batch_falls_back_to_i360_text(
    tmp_path: Path,
) -> None:
    """Video metadata extraction should parse expanded Insta360 GPS telemetry."""

    video_path = tmp_path / "VID_20260107_120100_00_022.insv"
    video_path.write_text("placeholder", encoding="utf-8")
    runner = SequencedTextCommandRunner(
        [
            TextCommandResult(
                0,
                "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n",
                "",
            ),
            TextCommandResult(
                0,
                "GPS Latitude                    : 38 deg 30' 0.36\" N\n"
                "GPS Longitude                   : 122 deg 24' 0.36\" W\n"
                "GPS Latitude                    : 38 deg 30' 0.72\" N\n"
                "GPS Longitude                   : 122 deg 24' 0.72\" W\n",
                "",
            ),
        ]
    )

    metadata = extract_local_embedded_gps_metadata_batch(
        [video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=10,
        runner=runner,
    )

    assert len(runner.calls) == 2
    assert runner.calls[1].args == ["exiftool", "-ee", str(video_path)]
    assert metadata[str(video_path)]["altitude_samples"] == []
    assert [
        (round(lon, 4), round(lat, 4)) for lon, lat in metadata[str(video_path)]["points"]
    ] == [(-122.4001, 38.5001), (-122.4002, 38.5002)]


def test_extract_local_embedded_gps_metadata_batch_prefers_i360_text_track(
    tmp_path: Path,
) -> None:
    """Insta360 extraction should prefer expanded tracks over one compact point."""

    video_path = tmp_path / "VID_20260107_120100_00_023.insv"
    video_path.write_text("placeholder", encoding="utf-8")
    runner = SequencedTextCommandRunner(
        [
            TextCommandResult(
                0,
                "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
                f"{video_path},38.4558966666667,-122.896601666667,38\n",
                "",
            ),
            TextCommandResult(
                0,
                "GPS Latitude                    : 38 deg 27' 21.23\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.77\" W\n"
                "GPS Latitude                    : 38 deg 27' 21.25\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.75\" W\n",
                "",
            ),
        ]
    )

    metadata = extract_local_embedded_gps_metadata_batch(
        [video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=10,
        runner=runner,
    )

    assert metadata[str(video_path)]["altitude_samples"] == [
        AltitudeSample(38.0, tag="GPSAltitude", reference="gps")
    ]
    assert [
        (round(lon, 6), round(lat, 6)) for lon, lat in metadata[str(video_path)]["points"]
    ] == [(-122.896603, 38.455897), (-122.896597, 38.455903)]


def test_extract_local_embedded_gps_metadata_handles_missing_exiftool(
    tmp_path: Path,
) -> None:
    """Missing ExifTool should not crash an opt-in Dagster extraction run."""

    media_path = tmp_path / "DJI_20260325150238_0001_D.JPG"
    media_path.write_text("placeholder", encoding="utf-8")

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(command[0])

    assert extract_local_embedded_gps_metadata(media_path, runner=fake_runner) == {
        "points": [],
        "altitude_samples": [],
    }


def test_embedded_gps_local_exposes_only_extraction_operations() -> None:
    """The local extractor should not re-export shared constants or parser helpers."""

    assert "VIDEO_EXTENSIONS" not in embedded_gps_local.__dict__
    assert "EXPANDED_VIDEO_GPS_EXTENSIONS" not in embedded_gps_local.__dict__
    assert "parse_exiftool_latlon_lines" not in embedded_gps_local.__dict__
    assert "parse_insta360_embedded_gps_text" not in embedded_gps_local.__dict__
    assert "extract_local_embedded_gps_points" not in embedded_gps_local.__dict__
    assert "extract_local_embedded_gps_points_batch" not in embedded_gps_local.__dict__
    assert set(embedded_gps_local.__all__) == {
        "extract_local_embedded_gps_metadata",
        "extract_local_embedded_gps_metadata_batch",
    }


def test_embedded_gps_metadata_contract_rejects_raw_point_lists() -> None:
    """Loader results stay mapping-shaped and discard retired raw-altitude values."""

    with pytest.raises(TypeError, match="metadata mappings"):
        embedded_gps.normalize_embedded_gps_result([(-122.4001, 38.5001)])  # type: ignore[arg-type]
    assert embedded_gps.normalize_embedded_gps_result(
        {"points": [(-122.4001, 38.5001)], "altitudes": [31.2]}
    ) == {"points": [(-122.4001, 38.5001)], "altitude_samples": []}


def test_embedded_gps_uses_shared_file_summary_without_reexporting_implementation() -> None:
    """Embedded metadata should share canonical fields without widening its surface."""

    assert embedded_gps._gps_file_summary is gps_metadata_summary.gps_file_summary
    assert "gps_file_summary" not in embedded_gps.__dict__
    assert "altitude_summary" not in embedded_gps.__dict__
    assert "altitude_summary_from_samples" not in embedded_gps.__dict__
    assert "coerce_altitudes_m" not in embedded_gps.__dict__
    assert "coerce_altitude_samples" not in embedded_gps.__dict__
    assert "altitudes" not in inspect.signature(embedded_gps.embedded_gps_summary).parameters
    assert set(embedded_gps.__all__) == {
        "EMBEDDED_GPS_MEDIA_EXTENSIONS",
        "EXPANDED_VIDEO_GPS_EXTENSIONS",
        "EmbeddedGpsBatchLoader",
        "EmbeddedGpsLoader",
        "EmbeddedGpsResult",
        "VIDEO_EXTENSIONS",
        "embedded_gps_summary",
        "media_supports_embedded_gps",
        "normalize_embedded_gps_result",
    }
