from __future__ import annotations

import subprocess
from pathlib import Path

from ihv_sorter import gps_sidecar


def test_exiftool_points_keeps_video_gps_points_when_exiftool_warns(monkeypatch) -> None:
    recorded: dict[str, list[str]] = {}
    video_file = Path("DJI_202510021649_002.mp4")

    def fake_run_text_command(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        recorded["args"] = args
        recorded["kwargs"] = list(kwargs.keys())
        return subprocess.CompletedProcess(
            args,
            1,
            stdout="38.5001,-122.4001\n38.5002,-122.4002\n",
            stderr="Warning: embedded GPS track is partial\n",
        )

    monkeypatch.setattr(gps_sidecar, "run_text_command", fake_run_text_command)

    points = gps_sidecar.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001), (-122.4002, 38.5002)]
    assert recorded["args"] == [
        "exiftool",
        "-ee",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
        str(video_file),
    ]


def test_exiftool_points_omits_embedded_track_flag_for_stills(monkeypatch) -> None:
    recorded: dict[str, list[str]] = {}
    image_file = Path("frame_0001.jpg")

    def fake_run_text_command(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        recorded["args"] = args
        recorded["kwargs"] = list(kwargs.keys())
        return subprocess.CompletedProcess(
            args,
            0,
            stdout="38.5001,-122.4001\n",
            stderr="",
        )

    monkeypatch.setattr(gps_sidecar, "run_text_command", fake_run_text_command)

    points = gps_sidecar.exiftool_points("exiftool", image_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    assert recorded["args"] == [
        "exiftool",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
        str(image_file),
    ]