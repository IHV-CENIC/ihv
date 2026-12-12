"""Tests for S3 embedded GPS media loading helpers."""

from __future__ import annotations

from pathlib import Path
from io import BytesIO
import threading
from types import SimpleNamespace

import pytest

from ingestion.media.gps_evidence import embedded_s3 as embedded_gps_s3
from ingestion.storage import s3_clients
from ingestion.gps.altitude_samples import AltitudeSample
from ingestion.media.gps_evidence.embedded_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from tests.support.subprocess_test_support import RecordingTextCommandRunner


@pytest.fixture
def header_reads(monkeypatch):
    """Record direct image-header requests without contacting S3."""
    calls = []

    def read(**kwargs):
        calls.append(kwargs)
        return {"Body": BytesIO(b"image header"), "ContentLength": 12}

    monkeypatch.setattr(
        embedded_gps_s3,
        "s3_client",
        lambda profile, endpoint: SimpleNamespace(get_object=read),
    )
    return calls


def test_load_s3_embedded_gps_metadata_passes_sample_density(
    monkeypatch,
) -> None:
    """S3 embedded extraction should preserve the requested GPS sample density."""

    seen: dict[str, object] = {}
    runner = RecordingTextCommandRunner()

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_suffix"] = Path(local_path).suffix
        seen["sample_every"] = sample_every
        seen["max_points"] = max_points
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("storage.s3.s3_cli.subprocess.run", runner)
    monkeypatch.setattr(
        "ingestion.media.gps_evidence.embedded_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )
    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV/SORTED/BLOCKS/H4/video.mp4",
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert seen["sample_every"] == 1
    assert seen["max_points"] == 90
    assert seen["local_path_suffix"] == ".mp4"


def test_load_s3_embedded_gps_metadata_batch_batches_local_exiftool(
    monkeypatch,
    header_reads,
) -> None:
    """Batched S3 extraction should download many files but batch local parsing."""

    keys = [
        "IHV/SORTED/BLOCKS/H4/DJI_001/image.JPG",
        "IHV/SORTED/BLOCKS/H4/DJI_001/video.MP4",
    ]
    batch_sizes: list[int] = []
    runner = RecordingTextCommandRunner()

    def fake_batch(local_paths, *, sample_every, max_points, **kwargs):
        batch_sizes.append(len(local_paths))
        return {
            str(local_path): {
                "points": [(-122.4001 - index / 10000, 38.5001 + index / 10000)],
                "altitude_samples": [AltitudeSample(30.0 + index)],
            }
            for index, local_path in enumerate(local_paths)
        }

    monkeypatch.setattr("storage.s3.s3_cli.subprocess.run", runner)
    monkeypatch.setattr(
        "ingestion.media.gps_evidence.embedded_local.extract_local_embedded_gps_metadata_batch",
        fake_batch,
    )

    metadata = load_s3_embedded_gps_metadata_batch(
        "ihv-cenic",
        keys,
        "https://s3-west.nrp-nautilus.io",
        90,
        sample_every=1,
    )

    assert sorted(metadata) == keys
    assert all(metadata[key]["points"] for key in keys)
    commands = [call.args for call in runner.calls]
    assert [command[1] for command in commands] == ["--endpoint-url"]
    assert commands[0][3:5] == ["s3", "cp"]
    assert commands[0][5] == f"s3://ihv-cenic/{keys[1]}"
    assert header_reads[0]["Key"] == keys[0]
    assert batch_sizes == [1, 1]


def test_load_s3_embedded_gps_metadata_uses_image_header_range(
    monkeypatch,
    header_reads,
) -> None:
    """Still images should try bounded S3 range reads before full downloads."""

    seen: dict[str, object] = {}
    runner = RecordingTextCommandRunner()

    def fake_extract(local_path, *, sample_every, max_points):
        seen["local_path_name"] = Path(local_path).name
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("storage.s3.s3_cli.subprocess.run", runner)
    monkeypatch.setattr(
        "ingestion.media.gps_evidence.embedded_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )

    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV/SORTED/BLOCKS/H4/DJI_001/image.JPG",
        "https://s3-west.nrp-nautilus.io",
        90,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    assert seen["local_path_name"] == "media-range.JPG"
    assert not runner.calls
    assert header_reads == [
        {
            "Bucket": "ihv-cenic",
            "Key": "IHV/SORTED/BLOCKS/H4/DJI_001/image.JPG",
            "Range": "bytes=0-4194303",
        }
    ]


def test_load_s3_embedded_gps_metadata_falls_back_after_empty_image_range(
    monkeypatch,
    header_reads,
) -> None:
    """Still images should fall back to full download when range metadata is empty."""

    extracted_paths: list[str] = []
    runner = RecordingTextCommandRunner()

    def fake_extract(local_path, *, sample_every, max_points):
        extracted_paths.append(Path(local_path).name)
        if len(extracted_paths) == 1:
            return {"points": [], "altitude_samples": []}
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(31.2)]}

    monkeypatch.setattr("storage.s3.s3_cli.subprocess.run", runner)
    monkeypatch.setattr(
        "ingestion.media.gps_evidence.embedded_local.extract_local_embedded_gps_metadata",
        fake_extract,
    )
    monkeypatch.setenv("MAP_AWS_CLI", "aws")

    metadata = load_s3_embedded_gps_metadata(
        "ihv-cenic",
        "IHV/SORTED/BLOCKS/H4/DJI_001/image.JPG",
        None,
        90,
    )

    assert metadata["points"] == [(-122.4001, 38.5001)]
    commands = [call.args for call in runner.calls]
    assert not commands
    assert len(header_reads) == 2
    assert "Range" not in header_reads[1]
    assert extracted_paths == ["media-range.JPG", "media.JPG"]


def test_s3_loader_does_not_reexport_local_extraction_helpers() -> None:
    """The S3 loader should expose only its own download and extraction entrypoints."""

    assert "extract_local_embedded_gps_metadata" not in embedded_gps_s3.__dict__
    assert "extract_local_embedded_gps_metadata_batch" not in embedded_gps_s3.__dict__
    assert "VIDEO_EXTENSIONS" not in embedded_gps_s3.__dict__
    assert "load_s3_embedded_gps_points" not in embedded_gps_s3.__dict__
    assert "load_s3_embedded_gps_points_batch" not in embedded_gps_s3.__dict__
    assert set(embedded_gps_s3.__all__) == {
        "load_s3_embedded_gps_metadata",
        "load_s3_embedded_gps_metadata_batch",
    }


def test_image_headers_reuse_client_and_close_bounded_bodies(monkeypatch, tmp_path) -> None:
    """Repeated header reads reuse one client and never stage an unbounded response."""
    builds = []
    bodies = []
    requests = []

    def read(**kwargs):
        requests.append(kwargs)
        body = BytesIO(b"123456789")
        bodies.append(body)
        return {"Body": body, "ContentLength": 9}

    def build(runtime):
        builds.append(runtime)
        return SimpleNamespace(get_object=read)

    monkeypatch.setattr(s3_clients, "build_s3_client", build)
    monkeypatch.setattr(s3_clients, "_THREAD_LOCAL", threading.local())
    monkeypatch.setenv("MAP_EMBEDDED_GPS_IMAGE_RANGE_BYTES", "4")
    for key in ["one.tif", "two.tif"]:
        assert embedded_gps_s3._download_s3_image_header_range(
            "bucket",
            key,
            "https://example.invalid",
            tmp_path / key,
        )
        assert (tmp_path / key).read_bytes() == b"1234"
    assert len(builds) == 1
    assert builds[0].endpoint_url == "https://example.invalid"
    assert (builds[0].connect_timeout, builds[0].read_timeout) == (10, 120)
    assert all(body.closed for body in bodies)
    assert [request["Range"] for request in requests] == ["bytes=0-3"] * 2


@pytest.mark.parametrize("operation", ["header", "full"])
def test_image_reads_resolve_endpoint_and_region_once(
    monkeypatch, tmp_path, operation
) -> None:
    """Both image read paths use the same resolved cache identity and defaults."""

    calls = []

    def read(**kwargs):
        return {"Body": BytesIO(b"image"), "ContentLength": 5}

    def build(runtime):
        calls.append((runtime.endpoint_url, runtime.region_name))
        return SimpleNamespace(get_object=read)

    monkeypatch.setattr(s3_clients, "build_s3_client", build)
    monkeypatch.setattr(s3_clients, "_THREAD_LOCAL", threading.local())
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://default.invalid")
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    path = tmp_path / "image.tif"

    def read_image(endpoint):
        if operation == "header":
            return embedded_gps_s3._download_s3_image_header_range(
                "bucket", "image.tif", endpoint, path
            )
        return embedded_gps_s3._download_s3_object("bucket", "image.tif", endpoint, path)

    read_image(None)
    assert calls == [("https://default.invalid", "us-west-2")]
    assert path.read_bytes() == b"image"
    read_image("https://override.invalid")
    assert calls[-1] == ("https://override.invalid", "us-west-2")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    read_image(None)
    assert calls[-1] == ("https://default.invalid", "us-east-1")


@pytest.mark.parametrize("code", ["InvalidRange", "AccessDenied"])
def test_image_range_failure_uses_full_download(monkeypatch, tmp_path, code) -> None:
    """Rejected range requests retain the existing full-object fallback."""
    from botocore.exceptions import ClientError

    def read(**kwargs):
        if "Range" in kwargs:
            raise ClientError({"Error": {"Code": code}}, "GetObject")
        return {"Body": BytesIO(b"full image")}

    monkeypatch.setattr(
        embedded_gps_s3,
        "s3_client",
        lambda profile, endpoint: SimpleNamespace(get_object=read),
    )
    runner = RecordingTextCommandRunner()
    monkeypatch.setattr("storage.s3.s3_cli.subprocess.run", runner)
    monkeypatch.setattr(
        "ingestion.media.gps_evidence.embedded_local.extract_local_embedded_gps_metadata",
        lambda *args, **kwargs: {"points": [(1.0, 2.0)], "altitude_samples": []},
    )
    result = load_s3_embedded_gps_metadata("bucket", "image.tif", None, 10)
    assert result["points"] == [(1.0, 2.0)]
    assert not runner.calls


def test_failed_header_read_closes_body(monkeypatch, tmp_path) -> None:
    """A transport failure while reading a header closes its connection body."""
    from botocore.exceptions import ReadTimeoutError

    class FailingBody(BytesIO):
        def read(self, size=-1):
            raise ReadTimeoutError(endpoint_url="https://example.invalid")

    body = FailingBody()
    monkeypatch.setattr(
        embedded_gps_s3,
        "s3_client",
        lambda profile, endpoint: SimpleNamespace(get_object=lambda **kwargs: {"Body": body}),
    )
    assert not embedded_gps_s3._download_s3_image_header_range(
        "bucket",
        "image.tif",
        None,
        tmp_path / "image.tif",
    )
    assert body.closed


def test_full_image_failure_closes_body_and_fails(monkeypatch, tmp_path) -> None:
    """A broken full-image transfer must fail rather than cache an empty result."""
    from botocore.exceptions import ReadTimeoutError

    class FailingBody(BytesIO):
        def read(self, size=-1):
            raise ReadTimeoutError(endpoint_url="https://example.invalid")

    body = FailingBody()
    monkeypatch.setattr(
        embedded_gps_s3,
        "s3_client",
        lambda profile, endpoint: SimpleNamespace(get_object=lambda **kwargs: {"Body": body}),
    )
    with pytest.raises(RuntimeError, match="Full media download failed"):
        load_s3_embedded_gps_metadata("bucket", "image.tif", None, 10)
    assert body.closed


def test_truncated_image_header_requests_full_fallback(monkeypatch, tmp_path) -> None:
    """A short response must not be accepted as a complete requested header."""
    body = BytesIO(b"short")
    monkeypatch.setattr(
        embedded_gps_s3,
        "s3_client",
        lambda profile, endpoint: SimpleNamespace(
            get_object=lambda **kwargs: {"Body": body, "ContentLength": 100},
        ),
    )
    assert not embedded_gps_s3._download_s3_image_header_range(
        "bucket",
        "image.tif",
        None,
        tmp_path / "image.tif",
    )
    assert body.closed
    assert not (tmp_path / "image.tif").exists()
