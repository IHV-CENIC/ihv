"""Tests for local embedded GPS extraction helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ihv_sorter import gps_exiftool
from map.ingestion.altitude_metadata import AltitudeSample
from map.ingestion import embedded_gps, embedded_gps_local
from map.ingestion.embedded_gps_local import (
    extract_local_embedded_gps_metadata_batch,
    extract_local_embedded_gps_points,
    extract_local_embedded_gps_points_batch,
)


def test_extract_local_embedded_gps_points_uses_video_track_flag(tmp_path: Path) -> None:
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
            stdout="38.5001,-122.4001\n",
            stderr="minor warning",
        )

    points = extract_local_embedded_gps_points(
        media_path,
        exiftool_cmd="exiftool",
        runner=fake_runner,
    )

    assert points == [(-122.4001, 38.5001)]
    assert seen_commands[0][:6] == [
        "exiftool",
        "-ee",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
    ]


def test_extract_local_embedded_gps_points_delegates_to_sorter_exiftool(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Map ingestion should reuse the sorter ExifTool GPS parser when available."""

    media_path = tmp_path / "LRV_20260107_120100_01_022.lrv"
    media_path.write_text("placeholder", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_exiftool_points(
        exiftool_cmd: str,
        media_file: Path,
        sample_every: int,
        max_points: int,
    ) -> list[tuple[float, float]]:
        seen["exiftool_cmd"] = exiftool_cmd
        seen["media_file"] = media_file
        seen["sample_every"] = sample_every
        seen["max_points"] = max_points
        return [(-122.4001, 38.5001)]

    monkeypatch.setattr(gps_exiftool, "exiftool_points", fake_exiftool_points)

    points = extract_local_embedded_gps_points(
        media_path,
        exiftool_cmd="sorter-exiftool",
        sample_every=7,
        max_points=12,
    )

    assert points == [(-122.4001, 38.5001)]
    assert seen == {
        "exiftool_cmd": "sorter-exiftool",
        "media_file": media_path,
        "sample_every": 7,
        "max_points": 12,
    }


def test_extract_local_embedded_gps_points_batch_maps_points_by_source(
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

    points = extract_local_embedded_gps_points_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=2,
        max_points=2,
        runner=fake_runner,
    )

    assert len(seen_commands) == 1
    assert "-ee" in seen_commands[0]
    assert points[str(image_path)] == [(-122.4001, 38.5001)]
    assert points[str(video_path)] == [(-122.4002, 38.5002)]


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
        "altitudes": [31.2],
        "points": [(-122.4001, 38.5001)],
    }
    assert metadata[str(video_path)] == {
        "altitude_samples": [
            AltitudeSample(32.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(33.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(34.2, tag="RelativeAltitude", reference="relative"),
        ],
        "altitudes": [32.2, 33.2, 34.2],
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
    assert metadata[str(video_path)]["altitudes"] == []
    assert [
        (round(lon, 4), round(lat, 4))
        for lon, lat in metadata[str(video_path)]["points"]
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

    assert metadata[str(video_path)]["altitudes"] == [38.0]
    assert [
        (round(lon, 6), round(lat, 6))
        for lon, lat in metadata[str(video_path)]["points"]
    ] == [(-122.896603, 38.455897), (-122.896597, 38.455903)]


def test_extract_local_embedded_gps_points_handles_missing_exiftool(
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

    assert extract_local_embedded_gps_points(media_path, runner=fake_runner) == []


def test_embedded_gps_local_exposes_only_extraction_operations() -> None:
    """The local extractor should not re-export shared constants or parser helpers."""

    assert "VIDEO_EXTENSIONS" not in embedded_gps_local.__dict__
    assert "EXPANDED_VIDEO_GPS_EXTENSIONS" not in embedded_gps_local.__dict__
    assert "parse_exiftool_latlon_lines" not in embedded_gps_local.__dict__
    assert "parse_insta360_embedded_gps_text" not in embedded_gps_local.__dict__
    assert set(embedded_gps_local.__all__) == {
        "extract_local_embedded_gps_metadata",
        "extract_local_embedded_gps_metadata_batch",
        "extract_local_embedded_gps_points",
        "extract_local_embedded_gps_points_batch",
    }


def test_embedded_gps_does_not_reexport_altitude_helpers() -> None:
    """The shared GPS module should not publish altitude implementation helpers."""

    assert "altitude_summary" not in embedded_gps.__dict__
    assert "altitude_summary_from_samples" not in embedded_gps.__dict__
    assert "coerce_altitudes_m" not in embedded_gps.__dict__
    assert "coerce_altitude_samples" not in embedded_gps.__dict__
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
