"""Regression tests for ExifTool-backed embedded GPS extraction."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from ihv_sorter import gps_exiftool
from ihv_sorter.gps_exiftool_parsing import (
    parse_exiftool_latlon_lines as shared_parse_exiftool_latlon_lines,
)
from ihv_sorter.scan_discovery_sources import VIDEO_EXTS as SORTER_VIDEO_EXTS


def test_exiftool_uses_discovery_video_extensions_for_mini_lrf(
    monkeypatch,
) -> None:
    """Treat Mini LRF files as videos through the shared discovery suffix owner."""
    recorded: dict[str, list[str]] = {}
    lrf_file = Path("DJI_20260325150238_0001.LRF")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a clean LRF ExifTool run with one GPS point."""
        recorded["args"] = args
        recorded["kwargs"] = list(kwargs.keys())
        return subprocess.CompletedProcess(
            args,
            0,
            stdout="38.5001,-122.4001\n",
            stderr="",
        )

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)

    points = gps_exiftool.exiftool_points("exiftool", lrf_file, sample_every=1, max_points=0)

    assert gps_exiftool.VIDEO_EXTS is SORTER_VIDEO_EXTS
    assert ".lrf" in SORTER_VIDEO_EXTS
    assert points == [(-122.4001, 38.5001)]
    assert recorded["args"] == [
        "exiftool",
        "-ee",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
        str(lrf_file),
    ]


def test_exiftool_points_keeps_video_gps_points_when_exiftool_warns(monkeypatch) -> None:
    """Keep parsed video GPS points even when ExifTool returns a warning exit code."""
    recorded: dict[str, list[str]] = {}
    video_file = Path("DJI_202510021649_002.mp4")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate ExifTool returning GPS points with a warning-only exit code."""
        recorded["args"] = args
        recorded["kwargs"] = list(kwargs.keys())
        return subprocess.CompletedProcess(
            args,
            1,
            stdout="38.5001,-122.4001\n38.5002,-122.4002\n",
            stderr="Warning: embedded GPS track is partial\n",
        )

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)

    points = gps_exiftool.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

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


def test_parse_insta360_embedded_gps_text_reads_expanded_blocks() -> None:
    """Parse repeated Insta360 GPS telemetry blocks from expanded ExifTool output."""
    points = gps_exiftool.parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Date/Time                   : 2026:01:07 21:01:01.4Z",
                "GPS Latitude                    : 38 deg 27' 21.23\" N",
                "GPS Longitude                   : 122 deg 53' 47.77\" W",
                "GPS Speed                       : 3.9775",
                "GPS Date/Time                   : 2026:01:07 21:01:01.5Z",
                "GPS Latitude                    : 38 deg 27' 21.25\" N",
                "GPS Longitude                   : 122 deg 53' 47.75\" W",
                "GPS Speed                       : 3.996",
            ]
        ),
        sample_every=1,
        max_points=0,
    )

    assert len(points) == 2
    assert points[0] == pytest.approx((-122.89660277777778, 38.45589722222222))
    assert points[1] == pytest.approx((-122.89659722222222, 38.45590277777778))


def test_parse_exiftool_latlon_lines_downsamples_full_stream() -> None:
    """Bounded compact ExifTool output should preserve the first and last GPS point."""

    points = gps_exiftool.parse_exiftool_latlon_lines(
        "\n".join(
            [
                "38.5001,-122.4001",
                "38.5002,-122.4002",
                "38.5003,-122.4003",
                "38.5004,-122.4004",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4004, 38.5004)]


def test_sorter_exiftool_module_reexports_shared_latlon_parser() -> None:
    """Keep the sorter ExifTool module as a stable facade for shared GPS parsing."""

    output = "\n".join(
        [
            "38.5001,-122.4001",
            "38.5002,-122.4002",
            "38.5003,-122.4003",
            "38.5004,-122.4004",
        ]
    )

    assert gps_exiftool.parse_exiftool_latlon_lines(
        output,
        sample_every=1,
        max_points=2,
    ) == shared_parse_exiftool_latlon_lines(
        output,
        sample_every=1,
        max_points=2,
    )


def test_parse_insta360_embedded_gps_text_downsamples_full_stream() -> None:
    """Bounded expanded Insta360 output should preserve the first and last GPS point."""

    points = gps_exiftool.parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Latitude: 38.5001 N",
                "GPS Longitude: 122.4001 W",
                "GPS Latitude: 38.5002 N",
                "GPS Longitude: 122.4002 W",
                "GPS Latitude: 38.5003 N",
                "GPS Longitude: 122.4003 W",
                "GPS Latitude: 38.5004 N",
                "GPS Longitude: 122.4004 W",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4004, 38.5004)]


def test_exiftool_points_falls_back_to_expanded_insta360_output(monkeypatch) -> None:
    """Use expanded ExifTool output when compact latitude/longitude output is empty."""
    calls: list[list[str]] = []
    video_file = Path("VID_20260107_120100_00_023.insv")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if "-p" in args:
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="no compact GPS")
        return subprocess.CompletedProcess(
            args,
            1,
            stdout=(
                "GPS Date/Time                   : 2026:01:07 21:01:01.4Z\n"
                "GPS Latitude                    : 38 deg 27' 21.23\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.77\" W\n"
            ),
            stderr="minor warning",
        )

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)

    points = gps_exiftool.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [pytest.approx((-122.89660277777778, 38.45589722222222))]
    assert calls == [
        [
            "exiftool",
            "-ee",
            "-n",
            "-GPSLatitude",
            "-GPSLongitude",
            "-p",
            "$GPSLatitude,$GPSLongitude",
            str(video_file),
        ],
        ["exiftool", "-ee", str(video_file)],
    ]


def test_exiftool_points_prefers_expanded_insta360_track(monkeypatch) -> None:
    """Prefer expanded Insta360 telemetry when compact output has only one point."""

    calls: list[list[str]] = []
    video_file = Path("VID_20260107_120100_00_023.insv")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if "-p" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                stdout="38.4558966666667,-122.896601666667\n",
                stderr="",
            )
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=(
                "GPS Date/Time                   : 2026:01:07 21:01:01.4Z\n"
                "GPS Latitude                    : 38 deg 27' 21.23\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.77\" W\n"
                "GPS Date/Time                   : 2026:01:07 21:01:01.5Z\n"
                "GPS Latitude                    : 38 deg 27' 21.25\" N\n"
                "GPS Longitude                   : 122 deg 53' 47.75\" W\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)

    points = gps_exiftool.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert len(points) == 2
    assert points[0] == pytest.approx((-122.89660277777778, 38.45589722222222))
    assert points[1] == pytest.approx((-122.89659722222222, 38.45590277777778))
    assert len(calls) == 2


def test_exiftool_points_omits_embedded_track_flag_for_stills(monkeypatch) -> None:
    """Skip the embedded-track flag when extracting GPS points from still images."""
    recorded: dict[str, list[str]] = {}
    image_file = Path("frame_0001.jpg")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a clean still-image ExifTool run with one GPS point."""
        recorded["args"] = args
        recorded["kwargs"] = list(kwargs.keys())
        return subprocess.CompletedProcess(
            args,
            0,
            stdout="38.5001,-122.4001\n",
            stderr="",
        )

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)

    points = gps_exiftool.exiftool_points("exiftool", image_file, sample_every=1, max_points=0)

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


def test_insv_lrv_proxy_returns_lrv_when_present(tmp_path: Path) -> None:
    """Resolve the `.lrv` proxy for an Insta360 `.insv` video when it exists."""
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"")
    lrv = tmp_path / "LRV_20250826_120921_01_001.lrv"
    lrv.write_bytes(b"")

    assert gps_exiftool.insv_lrv_proxy(insv) == lrv


def test_insv_lrv_proxy_returns_none_when_lrv_missing(tmp_path: Path) -> None:
    """Return `None` when the expected `.lrv` proxy file is absent."""
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"")

    assert gps_exiftool.insv_lrv_proxy(insv) is None


def test_insv_lrv_proxy_returns_none_for_non_vid_prefix(tmp_path: Path) -> None:
    """Ignore `.insv` files whose naming pattern does not imply an `.lrv` proxy."""
    insv = tmp_path / "CLIP_20250826_120921_00_001.insv"
    insv.write_bytes(b"")

    assert gps_exiftool.insv_lrv_proxy(insv) is None


def test_exiftool_points_uses_lrv_proxy_for_insv_on_network_path(
    tmp_path: Path, monkeypatch
) -> None:
    """For .insv on a network path, ExifTool receives the .lrv proxy, not the .insv."""
    recorded: dict[str, list[str]] = {}
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"\x00fake insv data")
    lrv = tmp_path / "LRV_20250826_120921_01_001.lrv"
    lrv.write_bytes(b"\x00fake lrv data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate ExifTool reading GPS data from a temporary local proxy file."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_exiftool, "_is_network_path", lambda _path: True)

    points = gps_exiftool.exiftool_points("exiftool", insv, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    used_path = Path(recorded["args"][-1])
    assert used_path.suffix == ".lrv", "Should have used the .lrv proxy, not the .insv"
    assert used_path != lrv, "Should be a temp copy, not the original .lrv path"
    assert not used_path.exists(), "Temp file should be cleaned up"


def test_exiftool_points_uses_temp_copy_for_video_on_network_path(
    tmp_path: Path, monkeypatch
) -> None:
    """Video files on network mounts are copied locally before ExifTool runs."""
    recorded: dict[str, list[str]] = {}
    video_file = tmp_path / "DJI_0001.mp4"
    video_file.write_bytes(b"\x00fake video data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate ExifTool reading GPS data from a temp-copied network video file."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_exiftool, "_is_network_path", lambda _path: True)

    points = gps_exiftool.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    used_path = Path(recorded["args"][-1])
    assert used_path != video_file, "Expected a temp-copy path, not the original network path"
    assert used_path.suffix == ".mp4", "Temp copy should preserve the original extension"
    assert not used_path.exists(), "Temp file should be cleaned up after ExifTool returns"


def test_exiftool_points_skips_temp_copy_for_video_on_local_path(
    tmp_path: Path, monkeypatch
) -> None:
    """Video files on local mounts are passed directly to ExifTool."""
    recorded: dict[str, list[str]] = {}
    video_file = tmp_path / "DJI_0001.mp4"
    video_file.write_bytes(b"\x00fake video data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate ExifTool reading GPS data directly from a local video path."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_exiftool, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_exiftool, "_is_network_path", lambda _path: False)

    points = gps_exiftool.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    assert recorded["args"][-1] == str(video_file), "Local video should use the original path"
