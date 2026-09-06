"""Regression tests for GPS sidecar parsing and exiftool integration helpers."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

from GIS.scripts.xml_namespaces import local_name
from scripts.ihv_sorter import (
    gps_coordinates,
    gps_localization,
    gps_sidecar,
    gps_sidecar_parsing,
    s3_media_localization,
)
from scripts.ihv_sorter.models import S3Context


def test_gps_values_and_sidecar_formats_have_direct_owners() -> None:
    """Keep coordinate policy separate from format parsing without a forwarding module."""
    assert gps_sidecar_parsing._local_name is local_name
    assert not hasattr(gps_sidecar_parsing, "_strip_namespace")
    assert gps_coordinates.coerce_gps_point("-122.4", "38.5") == (-122.4, 38.5)
    assert gps_coordinates.coerce_gps_point("-181", "38.5") is None
    assert gps_coordinates.coerce_gps_point("nan", "38.5") is None
    assert gps_coordinates.coerce_nonzero_gps_point("0", "0") is None
    assert not hasattr(gps_coordinates, "_coerce_float")
    assert gps_sidecar_parsing.parse_csv_points_text(
        "time,latitude,longitude\n0,38.5,-122.4\n"
    ) == [(-122.4, 38.5)]
    assert find_spec("scripts.ihv_sorter.gps_parsing") is None


def test_dead_sidecar_truncation_predicate_stays_absent() -> None:
    """Keep the unused warning-string predicate out of the sorter API."""

    assert "has_sidecar_truncation_warning" not in gps_sidecar.__dict__
    assert "has_sidecar_truncation_warning" not in gps_sidecar.__all__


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
        '<gpx><trk><trkseg><trkpt lat="38.5001" lon="-122.4001" /></trkseg></trk></gpx>'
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

    monkeypatch.setattr(s3_media_localization, "s3_download_rel", fake_download)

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

    with s3_media_localization.ensure_s3_media_local(s3ctx, virtual_video):
        pass

    srt_rel = f"M3M/set1/{stem}.SRT"
    assert srt_rel in downloaded, f"SRT sidecar not downloaded; got: {downloaded}"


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

    monkeypatch.setattr(s3_media_localization, "s3_download_rel", fake_download)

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


def test_s3_media_localization_owns_s3_path_helpers() -> None:
    """Expose normalized S3 path construction from the direct localization owner."""
    assert s3_media_localization.s3_key_from_rel("IHV_UPLOAD/_unsorted/", "/M3M/a.JPG") == (
        "IHV_UPLOAD/_unsorted/M3M/a.JPG"
    )


def test_gps_localization_does_not_reexport_s3_media_helpers() -> None:
    """Keep GPS sidecar parsing from becoming a compatibility S3-localization surface."""
    moved_names = {
        "cleanup_local_temp_path",
        "ensure_s3_media_local",
        "rel_posix_from_virtual",
        "s3_download_rel",
        "s3_key_from_rel",
    }

    assert moved_names.isdisjoint(gps_localization.__all__)
    assert all(not hasattr(gps_localization, name) for name in moved_names)
