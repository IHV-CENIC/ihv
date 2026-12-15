"""Verify temporary S3 files are removed across staging and consumer failures."""

from pathlib import Path

import pytest

from ingestion.sorter.gps import localization as gps_localization
from ingestion.sorter import s3_media_localization as localization
from ingestion.sorter.models import S3Context


@pytest.fixture
def s3ctx(tmp_path: Path) -> S3Context:
    """Use an isolated local tree without accessing S3."""

    root = tmp_path / "staged"
    root.mkdir()
    keys = ["uploads/set/clip.gpx", "uploads/set/clip.csv"]
    return S3Context(
        bucket="test-bucket",
        prefix="uploads",
        endpoint_url=None,
        virtual_root=tmp_path / "virtual",
        temp_root=root,
        keys=keys,
        key_set=set(keys),
        object_map={},
    )


@pytest.mark.parametrize("fail_consumer", [False, True])
def test_temporary_download_cleans_file_and_parents(s3ctx, monkeypatch, fail_consumer):
    """Release the staged file on both normal and exceptional context exits."""

    local = s3ctx.temp_root / "set/clip.MP4"
    local.parent.mkdir()
    local.write_bytes(b"media")
    monkeypatch.setattr(localization, "s3_download_rel", lambda *_args: local)

    def consume() -> None:
        with localization.temporary_s3_download(s3ctx, "set/clip.MP4") as staged:
            assert staged == local
            assert staged.read_bytes() == b"media"
            if fail_consumer:
                raise ValueError("consumer failed")

    if fail_consumer:
        with pytest.raises(ValueError, match="consumer failed"):
            consume()
    else:
        consume()
    assert s3ctx.temp_root.is_dir()
    assert list(s3ctx.temp_root.iterdir()) == []


def test_sidecar_staging_failure_releases_prior_downloads(s3ctx, monkeypatch):
    """Release the media and first sidecar if the next sidecar cannot download."""

    downloaded = []

    def download(_context, rel):
        downloaded.append(rel)
        if rel.endswith(".csv"):
            raise RuntimeError("sidecar download failed")
        local = s3ctx.temp_root / rel
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(b"staged")
        return local

    monkeypatch.setattr(localization, "s3_download_rel", download)
    with pytest.raises(RuntimeError, match="sidecar download failed"):
        with localization.ensure_s3_media_local(s3ctx, s3ctx.virtual_root / "set/clip.MP4"):
            pytest.fail("A failed sidecar must prevent consumer entry")

    assert downloaded == ["set/clip.MP4", "set/clip.gpx", "set/clip.csv"]
    assert list(s3ctx.temp_root.iterdir()) == []


@pytest.mark.parametrize("folder", [False, True], ids=["per-file", "folder"])
def test_gps_parser_failure_releases_sidecar(s3ctx, monkeypatch, folder):
    """Both GPS discovery paths release downloaded sidecars when parsing raises."""

    local = s3ctx.temp_root / "set/clip.gpx"
    local.parent.mkdir()
    local.write_bytes(b"invalid")
    monkeypatch.setattr(localization, "s3_download_rel", lambda *_args: local)

    def fail_parse(_path):
        raise ValueError("parser failed")

    monkeypatch.setattr(gps_localization, "parse_points_file", fail_parse)
    with pytest.raises(ValueError, match="parser failed"):
        if folder:
            gps_localization.parse_folder_sidecar_points_s3(s3ctx, s3ctx.virtual_root / "set")
        else:
            gps_localization.first_file_gps_point(
                s3ctx.virtual_root / "set/clip.MP4", s3ctx=s3ctx
            )
    assert list(s3ctx.temp_root.iterdir()) == []
