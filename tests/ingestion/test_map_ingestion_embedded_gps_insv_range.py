"""Check sparse INSV extraction, transport integrity, and full-file fallback."""

from io import BytesIO
from pathlib import Path
import struct

import pytest

from ingestion.media.gps_evidence import embedded_insv_range as ranges
from ingestion.media.gps_evidence import embedded_s3 as loader


class RangeSource:
    """Serve a synthetic large object without allocating its video payload."""

    def __init__(self):
        self.size = 8_000_000_000
        self.etag = '"original"'
        self.requests = []
        self.closed = False
        self.magic = True
        self.truncated = False
        self.changed = False
        self.head_count = 0

    def close(self):
        self.closed = True

    def head_object(self, **kwargs):
        self.head_count += 1
        return {
            "ContentLength": self.size,
            "ETag": '"changed"' if self.changed and self.head_count > 1 else self.etag,
            "LastModified": "unchanged",
        }

    def get_object(self, **kwargs):
        assert kwargs["IfMatch"] == self.etag
        start, end = map(int, kwargs["Range"].removeprefix("bytes=").split("-"))
        self.requests.append((start, end))
        data = bytearray(end - start + 1)
        if end == self.size - 1 and len(data) >= 78:
            struct.pack_into("<I", data, len(data) - 40, 1024)
            if self.magic:
                data[-32:] = b"8db42d694ccc418790edff439fe026bf"
        return {
            "Body": BytesIO(data[:-1] if self.truncated else data),
            "ContentRange": f"bytes {start}-{end}/{self.size}",
            "ETag": self.etag,
        }


@pytest.fixture
def source(monkeypatch):
    """Replace S3 transport while retaining range planning and extraction dispatch."""
    source = RangeSource()
    monkeypatch.setattr(ranges, "build_s3_client", lambda runtime: source)
    return source


def test_large_insv_uses_ranges_and_only_verified_fields(source, monkeypatch, tmp_path):
    """An eight-GB video must preserve offsets, cadence, and only trusted GPS fields."""

    def extract(path, *, sample_every, max_points):
        assert path.stat().st_size == source.size
        assert sample_every == 1 and max_points == 500
        assert path.stat().st_blocks * 512 < 6_000_000
        return {
            "points": [(1, 2)],
            "gps_samples": [{"point": [1, 2]}],
            "duration_seconds": 999,
        }

    monkeypatch.setattr(ranges, "extract_local_embedded_gps_metadata", extract)
    result = ranges.load_insv_range_metadata(
        "bucket", "video.insv", None, tmp_path / "video.insv", sample_every=1, max_points=500
    )
    assert result == {"points": [(1, 2)], "gps_samples": [{"point": [1, 2]}]}
    assert sum(end - start + 1 for start, end in source.requests) < 6_000_000
    assert source.closed


@pytest.mark.parametrize("failure", ["truncated", "changed"])
def test_range_integrity_failure_is_not_empty_gps(source, monkeypatch, tmp_path, failure):
    """Transport or version failures must not become cacheable no-GPS results."""
    setattr(source, failure, True)
    monkeypatch.setattr(
        ranges, "extract_local_embedded_gps_metadata", lambda *a, **kw: {"points": [(1, 2)]}
    )
    with pytest.raises(RuntimeError):
        ranges.load_insv_range_metadata(
            "bucket",
            "video.insv",
            None,
            tmp_path / "video.insv",
            sample_every=1,
            max_points=500,
        )
    assert source.closed


@pytest.mark.parametrize("batch", [False, True])
@pytest.mark.parametrize("has_gps", [False, True])
def test_range_dispatch_and_full_fallback(source, monkeypatch, batch, has_gps):
    """Both public loaders must use ranges and fall back only when GPS is absent."""
    downloads = []
    extractions = []
    payload = {"points": [(1, 2)], "altitude_samples": []}

    def extract(path, **kwargs):
        extractions.append(Path(path))
        return payload if has_gps or downloads else {"points": []}

    monkeypatch.setattr(ranges, "extract_local_embedded_gps_metadata", extract)
    monkeypatch.setattr(
        loader._embedded_gps_local, "extract_local_embedded_gps_metadata", extract
    )
    monkeypatch.setattr(
        loader, "_download_s3_object", lambda *args: downloads.append(args[1]) or True
    )
    if batch:
        result = loader.load_s3_embedded_gps_metadata_batch(
            "bucket", ["video.insv"], None, 500
        )["video.insv"]
    else:
        result = loader.load_s3_embedded_gps_metadata("bucket", "video.insv", None, 500)
    assert result == payload
    assert downloads == ([] if has_gps else ["video.insv"])
    assert all(not path.exists() for path in extractions)


def test_unknown_trailer_requests_full_fallback(source, tmp_path):
    """Unknown layouts must remain eligible for full-file metadata extraction."""
    source.magic = False
    assert (
        ranges.load_insv_range_metadata(
            "bucket",
            "video.insv",
            None,
            tmp_path / "video.insv",
            sample_every=1,
            max_points=500,
        )
        is None
    )


def test_video_batch_releases_staging_before_next_download(monkeypatch):
    """Full-video fallbacks must not accumulate across a batch."""
    paths = []

    def download(bucket, key, endpoint, path):
        assert all(not previous.exists() for previous in paths)
        path.write_bytes(b"video")
        paths.append(path)
        return True

    monkeypatch.setattr(loader, "_download_s3_object", download)
    monkeypatch.setattr(
        loader._embedded_gps_local,
        "extract_local_embedded_gps_metadata",
        lambda *a, **kw: {"points": [(1, 2)]},
    )
    result = loader.load_s3_embedded_gps_metadata_batch(
        "bucket", ["first.mp4", "second.mp4"], None, 500
    )
    assert len(result) == len(paths) == 2
    assert all(not path.exists() for path in paths)


@pytest.mark.parametrize("batch", [False, True])
def test_full_download_failure_is_not_empty_gps(monkeypatch, batch):
    """Failed full-file fallbacks must remain retryable errors."""
    from subprocess import CompletedProcess

    monkeypatch.setattr(
        loader._s3_cli,
        "run_aws_cli",
        lambda command: CompletedProcess(command, 1, stdout="", stderr="download failed"),
    )
    with pytest.raises(RuntimeError, match="Full media download failed"):
        if batch:
            loader.load_s3_embedded_gps_metadata_batch("bucket", ["video.mp4"], None, 500)
        else:
            loader.load_s3_embedded_gps_metadata("bucket", "video.mp4", None, 500)
