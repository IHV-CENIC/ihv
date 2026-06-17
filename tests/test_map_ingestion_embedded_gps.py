"""Tests for embedded GPS extraction helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ihv_sorter import gps_exiftool
from map.ingestion.embedded_gps import (
    extract_local_embedded_gps_points,
    parse_exiftool_gps_output,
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
