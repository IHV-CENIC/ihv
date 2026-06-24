"""Tests for embedded GPS extraction helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ihv_sorter import gps_exiftool
from map.ingestion.embedded_gps import (
    extract_local_embedded_gps_metadata_batch,
    extract_local_embedded_gps_points,
    extract_local_embedded_gps_points_batch,
)
from map.ingestion.embedded_gps_exiftool import (
    parse_exiftool_gps_metadata_csv,
    parse_exiftool_gps_output,
    parse_insta360_embedded_gps_text,
)
from map.ingestion.embedded_gps_s3 import (
    load_s3_embedded_gps_points,
    load_s3_embedded_gps_points_batch,
)


def test_parse_exiftool_gps_output_skips_invalid_and_samples_points() -> None:
    """Parse ExifTool latitude/longitude lines into bounded GPS points."""

    points = parse_exiftool_gps_output(
        "\n".join(
            [
                "not-a-point",
                "0,0",
                "38.5001,-122.4001",
                "38.5002,-122.4002",
                "95,-122.4",
                "38.5003,-122.4003",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4002, 38.5002)]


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


def test_extract_local_embedded_gps_metadata_batch_keeps_altitude_samples(
    tmp_path: Path,
) -> None:
    """Embedded metadata extraction should preserve altitude samples for averages."""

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
            ),
            stderr="",
        )

    metadata = extract_local_embedded_gps_metadata_batch(
        [image_path, video_path],
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=1,
        runner=fake_runner,
    )

    assert metadata[str(image_path)] == {
        "altitudes": [31.2],
        "points": [(-122.4001, 38.5001)],
    }
    assert metadata[str(video_path)] == {
        "altitudes": [32.2, 33.2],
        "points": [(-122.4002, 38.5002)],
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


def test_parse_insta360_embedded_gps_text_samples_and_limits_points() -> None:
    """Expanded GPS text parsing should support sampling and decimal hemisphere values."""

    points = parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Latitude: 38.5001 N",
                "GPS Longitude: 122.4001 W",
                "GPS Latitude: 38.5002 N",
                "GPS Longitude: 122.4002 W",
                "GPS Latitude: 38.5003 N",
                "GPS Longitude: 122.4003 W",
            ]
        ),
        sample_every=2,
        max_points=1,
    )

    assert points == [(-122.4001, 38.5001)]


def test_parse_exiftool_gps_metadata_csv_prefers_relative_altitude() -> None:
    """Raw ExifTool CSV parsing should choose relative altitude when present."""

    metadata = parse_exiftool_gps_metadata_csv(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude,AbsoluteAltitude,"
            "RelativeAltitude\n"
            "image.jpg,38.5001,-122.4001,91.2,101.2,31.2\n"
            "image.jpg,38.5002,-122.4002,92.2,102.2,\n"
        ),
        sample_every=1,
        max_points=1,
    )

    assert metadata["image.jpg"] == {
        "altitudes": [31.2, 92.2],
        "points": [(-122.4001, 38.5001)],
    }


def test_load_s3_embedded_gps_points_passes_sample_density(
    monkeypatch,
) -> None:
    """S3 embedded extraction should preserve the requested GPS sample density."""

    seen: dict[str, object] = {}

    def fake_run(command, *, check, capture_output, text):
        seen["download_command"] = command
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_suffix"] = Path(local_path).suffix
        seen["sample_every"] = sample_every
        seen["max_points"] = max_points
        return {"points": [(-122.4001, 38.5001)], "altitudes": [31.2]}

    monkeypatch.setattr("map.ingestion.embedded_gps_s3.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_s3.extract_local_embedded_gps_metadata",
        fake_extract,
    )

    points = load_s3_embedded_gps_points(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/video.mp4",
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert points == [(-122.4001, 38.5001)]
    assert seen["sample_every"] == 1
    assert seen["max_points"] == 90
    assert seen["local_path_suffix"] == ".mp4"


def test_load_s3_embedded_gps_points_batch_batches_local_exiftool(
    monkeypatch,
) -> None:
    """Batched S3 extraction should download many files but batch local parsing."""

    keys = [
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/video.MP4",
    ]
    commands: list[list[str]] = []
    batch_sizes: list[int] = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_batch(local_paths, *, sample_every, max_points):
        batch_sizes.append(len(local_paths))
        return {
            str(local_path): {
                "points": [(-122.4001 - index / 10000, 38.5001 + index / 10000)],
                "altitudes": [30.0 + index],
            }
            for index, local_path in enumerate(local_paths)
        }

    monkeypatch.setattr("map.ingestion.embedded_gps_s3.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_s3.extract_local_embedded_gps_metadata_batch",
        fake_batch,
    )

    points = load_s3_embedded_gps_points_batch(
        "ihv-cenic",
        keys,
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert sorted(points) == keys
    assert all(points[key] for key in keys)
    assert [command[1] for command in commands] == ["--endpoint-url", "--endpoint-url"]
    assert commands[0][3:5] == ["s3api", "get-object"]
    assert commands[1][3:5] == ["s3", "cp"]
    assert commands[1][5] == f"s3://ihv-cenic/{keys[1]}"
    assert batch_sizes == [1, 1]


def test_load_s3_embedded_gps_points_uses_image_header_range(
    monkeypatch,
) -> None:
    """Still images should try bounded S3 range reads before full downloads."""

    seen: dict[str, object] = {}

    def fake_run(command, *, check, capture_output, text):
        seen["download_command"] = command
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_name"] = Path(local_path).name
        return {"points": [(-122.4001, 38.5001)], "altitudes": [31.2]}

    monkeypatch.setattr("map.ingestion.embedded_gps_s3.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_s3.extract_local_embedded_gps_metadata",
        fake_extract,
    )

    points = load_s3_embedded_gps_points(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "https://s3-west.nrp-nautilus.io",
        90,
    )

    assert points == [(-122.4001, 38.5001)]
    assert seen["local_path_name"] == "media-range.JPG"
    assert seen["download_command"][1:] == [
        "--endpoint-url",
        "https://s3-west.nrp-nautilus.io",
        "s3api",
        "get-object",
        "--bucket",
        "ihv-cenic",
        "--key",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        "--range",
        "bytes=0-4194303",
        seen["download_command"][-1],
    ]


def test_load_s3_embedded_gps_points_falls_back_after_empty_image_range(
    monkeypatch,
) -> None:
    """Still images should fall back to full download when range metadata is empty."""

    commands: list[list[str]] = []
    extracted_paths: list[str] = []

    def fake_run(command, *, check, capture_output, text):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def fake_extract(local_path, *, sample_every, max_points):
        extracted_paths.append(Path(local_path).name)
        if len(extracted_paths) == 1:
            return {"points": [], "altitudes": []}
        return {"points": [(-122.4001, 38.5001)], "altitudes": [31.2]}

    monkeypatch.setattr("map.ingestion.embedded_gps_s3.subprocess.run", fake_run)
    monkeypatch.setattr(
        "map.ingestion.embedded_gps_s3.extract_local_embedded_gps_metadata",
        fake_extract,
    )

    points = load_s3_embedded_gps_points(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/DJI_001/image.JPG",
        None,
        90,
    )

    assert points == [(-122.4001, 38.5001)]
    assert [command[0] for command in commands] == ["aws", "aws"]
    assert commands[0][1:4] == ["s3api", "get-object", "--bucket"]
    assert commands[1][1:3] == ["s3", "cp"]
    assert extracted_paths == ["media-range.JPG", "media.JPG"]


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
