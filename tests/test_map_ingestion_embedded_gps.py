"""Tests for local embedded GPS extraction helpers."""

from __future__ import annotations

import inspect
import subprocess
from pathlib import Path

import pytest

from map.ingestion.altitude_samples import AltitudeSample
from map.ingestion import embedded_gps, embedded_gps_local, gps_metadata_summary
from map.ingestion.embedded_gps_local import (
    extract_local_embedded_gps_metadata,
    extract_local_embedded_gps_metadata_batch,
)


def test_extract_local_embedded_gps_metadata_uses_video_track_flag(tmp_path: Path) -> None:
    """Video files should use ExifTool embedded-track extraction."""

    seen_commands: list[list[str]] = []
    media_path = tmp_path / "VID_20260107_120100_00_022.insv"
    media_path.write_text("placeholder", encoding="utf-8")

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        seen_commands.append(command)
        return subprocess.CompletedProcess(
            command,
            1,
            stdout=(f"SourceFile,GPSLatitude,GPSLongitude\n{media_path},38.5001,-122.4001\n"),
            stderr="minor warning",
        )

    metadata = extract_local_embedded_gps_metadata(
        media_path,
        exiftool_cmd="exiftool",
        runner=fake_runner,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert seen_commands[0][:6] == [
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
    seen_commands: list[list[str]] = []
    monkeypatch.setenv("MAP_EXIFTOOL_CMD", "retired-exiftool")

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        seen_commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout="SourceFile,GPSLatitude,GPSLongitude\n",
            stderr="",
        )

    extract_local_embedded_gps_metadata(media_path, runner=fake_runner)

    assert seen_commands == [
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
            "-CreateDate",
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
    seen_commands: list[list[str]] = []

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        seen_commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "SourceFile,GPSLatitude,GPSLongitude\n"
                f"{image_path},38.5001,-122.4001\n"
                f"{video_path},38.5002,-122.4002\n"
                f"{video_path},38.5003,-122.4003\n"
            ),
            stderr="",
        )

    metadata = extract_local_embedded_gps_metadata_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=2,
        max_points=2,
        runner=fake_runner,
    )

    assert len(seen_commands) == 1
    assert "-ee" in seen_commands[0]
    assert metadata[str(image_path)]["points"] == [(-122.4001, 38.5001)]
    assert metadata[str(video_path)]["points"] == [(-122.4002, 38.5002)]


def test_extract_local_embedded_gps_metadata_records_camera_capture_fields(
    tmp_path: Path,
) -> None:
    """Still-image extraction should retain normalized Exif capture identity."""

    media_path = tmp_path / "DSC00147.ARW"
    media_path.write_text("placeholder", encoding="utf-8")

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "SourceFile,DateTimeOriginal,CreateDate,Make,Model\n"
                f"{media_path},2026:08:06 16:12:57,2026:08:06 16:12:58,SONY,ILCE-7CR\n"
            ),
            stderr="",
        )

    metadata = extract_local_embedded_gps_metadata(media_path, runner=fake_runner)

    assert metadata == {
        "altitude_samples": [],
        "camera_make": "SONY",
        "camera_model": "ILCE-7CR",
        "capture_datetime": "2026-08-06T16:12:57",
        "capture_datetime_source": "DateTimeOriginal",
        "points": [],
    }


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

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude,AbsoluteAltitude,"
                "RelativeAltitude\n"
                f"{image_path},38.5001,-122.4001,91.2,101.2,31.2\n"
                f"{video_path},38.5002,-122.4002,92.2,102.2,32.2\n"
                f"{video_path},38.5003,-122.4003,93.2,103.2,33.2\n"
                f"{video_path},38.5004,-122.4004,94.2,104.2,34.2\n"
            ),
            stderr="",
        )

    metadata = extract_local_embedded_gps_metadata_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=2,
        runner=fake_runner,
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
    commands: list[list[str]] = []

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        if "-csv" in command:
            return subprocess.CompletedProcess(
                command,
                0,
                "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n",
                "",
            )
        return subprocess.CompletedProcess(
            command,
            0,
            (
                "GPS Latitude                    : 38 deg 30' 0.36\" N\n"
                "GPS Longitude                   : 122 deg 24' 0.36\" W\n"
                "GPS Latitude                    : 38 deg 30' 0.72\" N\n"
                "GPS Longitude                   : 122 deg 24' 0.72\" W\n"
            ),
            "",
        )

    metadata = extract_local_embedded_gps_metadata_batch(
        [video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=10,
        runner=fake_runner,
    )

    assert len(commands) == 2
    assert commands[1] == ["exiftool", "-ee", str(video_path)]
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

    def fake_runner(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        if "-csv" in command:
            return subprocess.CompletedProcess(
                command,
                0,
                (
                    "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
                    f"{video_path},38.4558966666667,-122.896601666667,38\n"
                ),
                "",
            )
        return subprocess.CompletedProcess(
            command,
            0,
            (
                "GPS Latitude                    : 38 deg 27' 21.23\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.77\" W\n"
                "GPS Latitude                    : 38 deg 27' 21.25\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.75\" W\n"
            ),
            "",
        )

    metadata = extract_local_embedded_gps_metadata_batch(
        [video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=10,
        runner=fake_runner,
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
