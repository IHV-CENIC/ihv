"""Regression tests for GPS sidecar parsing and exiftool integration helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ihv_sorter import gps_localization, gps_sidecar
from ihv_sorter.models import S3Context


def test_extract_sidecar_points_parses_srt_sidecar(tmp_path: Path) -> None:
    """Parse GPS points from a lowercase `.srt` sidecar next to a media file."""
    srt = tmp_path / "DJI_20260325121532_0001_D_point0.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:00,033\n"
        "[latitude: 38.5001] [longitude: -122.4001]\n\n"
        "2\n00:00:00,033 --> 00:00:00,066\n"
        "[latitude: 38.5002] [longitude: -122.4002]\n\n"
    )
    video = tmp_path / "DJI_20260325121532_0001_D_point0.MP4"
    video.write_bytes(b"")

    points = gps_sidecar.extract_sidecar_points(video)

    assert len(points) == 2
    assert points[0] == (-122.4001, 38.5001)


def test_extract_sidecar_points_parses_uppercase_srt_sidecar(tmp_path: Path) -> None:
    """Accept uppercase `.SRT` sidecars when extracting GPS points."""
    srt = tmp_path / "DJI_20260325121532_0001_D_point0.SRT"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:00,033\n[latitude: 38.5001] [longitude: -122.4001]\n\n"
    )
    video = tmp_path / "DJI_20260325121532_0001_D_point0.MP4"
    video.write_bytes(b"")

    points = gps_sidecar.extract_sidecar_points(video)

    assert len(points) == 1
    assert points[0] == (-122.4001, 38.5001)


def test_extract_sidecar_points_parses_short_label_srt_sidecar(tmp_path: Path) -> None:
    """Keep the sorter-sidecar parser's short `lat` and `lon` labels supported."""
    srt = tmp_path / "DJI_20260325121532_0001_D_point0.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:00,033\n[lat: 38.5001] [lon: -122.4001]\n")
    video = tmp_path / "DJI_20260325121532_0001_D_point0.MP4"
    video.write_bytes(b"")

    points = gps_sidecar.extract_sidecar_points(video)

    assert points == [(-122.4001, 38.5001)]


def test_extract_sidecar_points_parses_short_key_csv_sidecar(tmp_path: Path) -> None:
    """Keep the sorter-sidecar parser's short `lat` and `lon` CSV headers supported."""
    csv_sidecar = tmp_path / "DJI_20260325121532_0001_D_point0.csv"
    csv_sidecar.write_text("time,lat,lon\n0,38.5001,-122.4001\n")
    video = tmp_path / "DJI_20260325121532_0001_D_point0.MP4"
    video.write_bytes(b"")

    points = gps_sidecar.extract_sidecar_points(video)

    assert points == [(-122.4001, 38.5001)]


def test_extract_sidecar_points_parses_gpx_sidecar(tmp_path: Path) -> None:
    """Parse GPS points from a GPX sidecar next to a media file."""
    gpx = tmp_path / "DJI_20260325121532_0001_D_point0.gpx"
    gpx.write_text(
        "<gpx><trk><trkseg><trkpt lat=\"38.5001\" lon=\"-122.4001\" />"
        "</trkseg></trk></gpx>"
    )
    video = tmp_path / "DJI_20260325121532_0001_D_point0.MP4"
    video.write_bytes(b"")

    points = gps_sidecar.extract_sidecar_points(video)

    assert points == [(-122.4001, 38.5001)]


def test_ensure_s3_media_local_downloads_uppercase_srt_sidecar(
    tmp_path: Path, monkeypatch
) -> None:
    """Download an uppercase S3 sidecar before localizing a virtual media file."""
    virtual_root = tmp_path / "virtual"
    temp_root = tmp_path / "tmp"
    virtual_root.mkdir()
    temp_root.mkdir()

    bucket = "test-bucket"
    prefix = "IHV_UPLOAD/_unsorted"
    stem = "DJI_20260325121532_0001_D_point0"
    video_key = f"{prefix}/M3M/set1/{stem}.MP4"
    srt_key = f"{prefix}/M3M/set1/{stem}.SRT"
    key_set = {video_key, srt_key}

    downloaded: list[str] = []

    def fake_download(s3ctx: S3Context, rel_posix: str) -> Path:
        """Materialize a downloaded sidecar file inside the temporary S3-localization root."""
        local = temp_root / rel_posix
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text("[latitude: 38.5001] [longitude: -122.4001]\n")
        downloaded.append(rel_posix)
        return local

    monkeypatch.setattr(gps_localization, "s3_download_rel", fake_download)

    s3ctx = S3Context(
        bucket=bucket,
        prefix=prefix,
        endpoint_url=None,
        virtual_root=virtual_root,
        temp_root=temp_root,
        keys=list(key_set),
        key_set=key_set,
        object_map={},
    )
    virtual_video = virtual_root / "M3M" / "set1" / f"{stem}.MP4"
    virtual_video.parent.mkdir(parents=True, exist_ok=True)
    virtual_video.write_bytes(b"")

    with gps_localization.ensure_s3_media_local(s3ctx, virtual_video):
        pass

    srt_rel = f"M3M/set1/{stem}.SRT"
    assert srt_rel in downloaded, f"SRT sidecar not downloaded; got: {downloaded}"


def test_exiftool_points_keeps_video_gps_points_when_exiftool_warns(monkeypatch) -> None:
    """Keep parsed video GPS points even when exiftool returns a warning exit code."""
    recorded: dict[str, list[str]] = {}
    video_file = Path("DJI_202510021649_002.mp4")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate exiftool returning GPS points with a warning-only exit code."""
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
    """Skip the embedded-track flag when extracting GPS points from still images."""
    recorded: dict[str, list[str]] = {}
    image_file = Path("frame_0001.jpg")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a clean still-image exiftool run with one GPS point."""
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


def test_first_file_gps_point_returns_first_point_from_local_srt(tmp_path: Path) -> None:
    """Return the first GPS coordinate from a local sidecar when present."""
    srt = tmp_path / "DJI_20260325121532_0001_D_point0.SRT"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:00,033\n"
        "[latitude: 38.4560] [longitude: -122.8980]\n\n"
        "2\n00:00:00,033 --> 00:00:00,066\n"
        "[latitude: 38.4562] [longitude: -122.8982]\n\n"
    )
    image = tmp_path / "DJI_20260325121532_0001_D_point0.JPG"
    image.write_bytes(b"")

    point = gps_localization.first_file_gps_point(image, s3ctx=None)

    assert point == (-122.8980, 38.4560)


def test_first_file_gps_point_returns_none_when_no_sidecar(tmp_path: Path) -> None:
    """Return `None` when a local media file has no discoverable sidecar."""
    image = tmp_path / "DJI_20260325121532_0001_D_point0.JPG"
    image.write_bytes(b"")

    point = gps_localization.first_file_gps_point(image, s3ctx=None)

    assert point is None


def test_first_file_gps_point_downloads_s3_srt_and_returns_first_point(
    tmp_path: Path, monkeypatch
) -> None:
    """Download the S3 sidecar and return its first GPS point for a virtual media file."""
    virtual_root = tmp_path / "virtual"
    temp_root = tmp_path / "tmp"
    virtual_root.mkdir()
    temp_root.mkdir()

    prefix = "IHV_UPLOAD/_unsorted"
    stem = "DJI_20260325121532_0001_D_point0"
    srt_key = f"{prefix}/M3M/set1/{stem}.SRT"
    key_set = {srt_key}

    def fake_download(s3ctx: S3Context, rel_posix: str) -> Path:
        """Materialize a downloaded S3 sidecar containing one GPS-bearing subtitle frame."""
        local = temp_root / rel_posix
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text(
            "1\n00:00:00,000 --> 00:00:00,033\n[latitude: 38.4560] [longitude: -122.8980]\n\n"
        )
        return local

    monkeypatch.setattr(gps_localization, "s3_download_rel", fake_download)

    s3ctx = S3Context(
        bucket="test-bucket",
        prefix=prefix,
        endpoint_url=None,
        virtual_root=virtual_root,
        temp_root=temp_root,
        keys=list(key_set),
        key_set=key_set,
        object_map={},
    )
    virtual_image = virtual_root / "M3M" / "set1" / f"{stem}.JPG"
    virtual_image.parent.mkdir(parents=True, exist_ok=True)
    virtual_image.write_bytes(b"")

    point = gps_localization.first_file_gps_point(virtual_image, s3ctx=s3ctx)

    assert point == (-122.8980, 38.4560)


def test_first_file_gps_point_returns_none_when_no_s3_sidecar(
    tmp_path: Path,
) -> None:
    """Return `None` when an S3-backed media file has no matching sidecar key."""
    virtual_root = tmp_path / "virtual"
    temp_root = tmp_path / "tmp"
    virtual_root.mkdir()
    temp_root.mkdir()

    prefix = "IHV_UPLOAD/_unsorted"
    stem = "DJI_20260325121532_0001_D_point0"
    # No sidecar keys in key_set
    key_set: set[str] = {f"{prefix}/M3M/set1/{stem}.JPG"}

    s3ctx = S3Context(
        bucket="test-bucket",
        prefix=prefix,
        endpoint_url=None,
        virtual_root=virtual_root,
        temp_root=temp_root,
        keys=list(key_set),
        key_set=key_set,
        object_map={},
    )
    virtual_image = virtual_root / "M3M" / "set1" / f"{stem}.JPG"
    virtual_image.parent.mkdir(parents=True, exist_ok=True)
    virtual_image.write_bytes(b"")

    point = gps_localization.first_file_gps_point(virtual_image, s3ctx=s3ctx)

    assert point is None


def test_insv_lrv_proxy_returns_lrv_when_present(tmp_path: Path) -> None:
    """Resolve the `.lrv` proxy for an Insta360 `.insv` video when it exists."""
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"")
    lrv = tmp_path / "LRV_20250826_120921_01_001.lrv"
    lrv.write_bytes(b"")

    assert gps_sidecar._insv_lrv_proxy(insv) == lrv


def test_insv_lrv_proxy_returns_none_when_lrv_missing(tmp_path: Path) -> None:
    """Return `None` when the expected `.lrv` proxy file is absent."""
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"")

    assert gps_sidecar._insv_lrv_proxy(insv) is None


def test_insv_lrv_proxy_returns_none_for_non_vid_prefix(tmp_path: Path) -> None:
    """Ignore `.insv` files whose naming pattern does not imply an `.lrv` proxy."""
    insv = tmp_path / "CLIP_20250826_120921_00_001.insv"
    insv.write_bytes(b"")

    assert gps_sidecar._insv_lrv_proxy(insv) is None


def test_exiftool_points_uses_lrv_proxy_for_insv_on_network_path(
    tmp_path: Path, monkeypatch
) -> None:
    """For .insv on a network path, exiftool receives the .lrv proxy, not the .insv."""
    recorded: dict[str, list[str]] = {}
    insv = tmp_path / "VID_20250826_120921_00_001.insv"
    insv.write_bytes(b"\x00fake insv data")
    lrv = tmp_path / "LRV_20250826_120921_01_001.lrv"
    lrv.write_bytes(b"\x00fake lrv data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate exiftool reading GPS data from a temporary local proxy file."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_sidecar, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_sidecar, "_is_network_path", lambda _path: True)

    points = gps_sidecar.exiftool_points("exiftool", insv, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    used_path = Path(recorded["args"][-1])
    assert used_path.suffix == ".lrv", "Should have used the .lrv proxy, not the .insv"
    assert used_path != lrv, "Should be a temp copy, not the original .lrv path"
    assert not used_path.exists(), "Temp file should be cleaned up"


def test_exiftool_points_uses_temp_copy_for_video_on_network_path(
    tmp_path: Path, monkeypatch
) -> None:
    """Video files on network mounts are copied locally before exiftool runs."""
    recorded: dict[str, list[str]] = {}
    video_file = tmp_path / "DJI_0001.mp4"
    video_file.write_bytes(b"\x00fake video data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate exiftool reading GPS data from a temp-copied network video file."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_sidecar, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_sidecar, "_is_network_path", lambda _path: True)

    points = gps_sidecar.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    used_path = Path(recorded["args"][-1])
    assert used_path != video_file, "Expected a temp-copy path, not the original network path"
    assert used_path.suffix == ".mp4", "Temp copy should preserve the original extension"
    assert not used_path.exists(), "Temp file should be cleaned up after exiftool returns"


def test_exiftool_points_skips_temp_copy_for_video_on_local_path(
    tmp_path: Path, monkeypatch
) -> None:
    """Video files on local mounts are passed directly to exiftool."""
    recorded: dict[str, list[str]] = {}
    video_file = tmp_path / "DJI_0001.mp4"
    video_file.write_bytes(b"\x00fake video data")

    def fake_run_text_command(
        args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Simulate exiftool reading GPS data directly from a local video path."""
        recorded["args"] = list(args)
        return subprocess.CompletedProcess(args, 0, stdout="38.5001,-122.4001\n", stderr="")

    monkeypatch.setattr(gps_sidecar, "run_text_command", fake_run_text_command)
    monkeypatch.setattr(gps_sidecar, "_is_network_path", lambda _path: False)

    points = gps_sidecar.exiftool_points("exiftool", video_file, sample_every=1, max_points=0)

    assert points == [(-122.4001, 38.5001)]
    assert recorded["args"][-1] == str(video_file), "Local video should use the original path"
