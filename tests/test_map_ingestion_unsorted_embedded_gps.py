"""Tests for unsorted embedded GPS attachment helpers."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError
from botocore.response import StreamingBody

from map.ingestion.altitude_samples import AltitudeSample
from map.ingestion import embedded_gps_cache_s3
from map.ingestion import unsorted_embedded_gps
from map.ingestion import unsorted_embedded_gps_cache
from map.ingestion import unsorted_embedded_gps_records
from map.ingestion.unsorted_embedded_gps_cache import (
    UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
)
from map.ingestion.unsorted_embedded_gps import (
    UnsortedEmbeddedGpsSettings,
    add_embedded_gps_metadata,
)


def _media_file_record() -> dict[str, Any]:
    """Build one mutable unsorted media file record for cache tests."""

    return {
        "etag": "etag-1",
        "extension": ".jpg",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/DJI_0001.JPG",
        "last_modified": "2026-06-24T12:00:00+00:00",
        "role": "media",
        "size": 100,
    }


def _extraction_settings(
    *,
    cache_root: str | Path | None = None,
    max_files: int = 1,
    max_media_bytes: int = 0,
    sample_every: int = 1,
) -> UnsortedEmbeddedGpsSettings:
    """Build focused extraction settings for coordinator tests."""

    return UnsortedEmbeddedGpsSettings(
        endpoint_url=None,
        max_points=12,
        max_files=max_files,
        max_media_bytes=max_media_bytes,
        sample_every=sample_every,
        cache_root=cache_root,
    )


def test_unsorted_embedded_gps_cache_exposes_only_cache_operations() -> None:
    """The cache owner should not re-export artifact or direct-S3 implementation helpers."""

    assert "ArtifactLocation" not in unsorted_embedded_gps_cache.__dict__
    assert "is_s3_uri" not in unsorted_embedded_gps_cache.__dict__
    assert "join_artifact_uri" not in unsorted_embedded_gps_cache.__dict__
    assert "read_json_report" not in unsorted_embedded_gps_cache.__dict__
    assert "write_json_report" not in unsorted_embedded_gps_cache.__dict__
    assert "_s3_cache_client" not in unsorted_embedded_gps_cache.__dict__
    assert "_cached_s3_cache_client" not in unsorted_embedded_gps_cache.__dict__
    assert set(unsorted_embedded_gps_cache.__all__) == {
        "UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
        "cached_unsorted_embedded_gps_metadata",
        "unsorted_embedded_gps_cache_path",
        "write_unsorted_embedded_gps_cache",
    }
    assert set(embedded_gps_cache_s3.__all__) == {
        "read_s3_cache_payload",
        "write_s3_cache_payload",
    }


def test_add_embedded_gps_metadata_reuses_unsorted_cache(tmp_path: Path) -> None:
    """Unsorted embedded GPS extraction should reuse cached object metadata."""

    assert UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION == 6

    first_files = [_media_file_record()]
    loader_calls: list[str] = []

    def first_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        loader_calls.append(key)
        assert bucket == "ihv-cenic"
        assert endpoint_url is None
        assert max_points == 12
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(34.25)]}

    add_embedded_gps_metadata(
        "ihv-cenic",
        first_files,
        settings=_extraction_settings(cache_root=tmp_path),
        embedded_gps_loader=first_loader,
    )

    assert loader_calls == ["IHV_UPLOAD/_unsorted/Mini/set/DJI_0001.JPG"]
    assert first_files[0]["embedded_gps_metadata"]["point_count"] == 1
    assert len(list(tmp_path.glob("unsorted/*/*.json"))) == 1

    second_files = [_media_file_record()]

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("cached unsorted embedded GPS metadata was not reused")

    add_embedded_gps_metadata(
        "ihv-cenic",
        second_files,
        settings=_extraction_settings(cache_root=tmp_path),
        embedded_gps_loader=unexpected_loader,
    )

    assert second_files[0]["embedded_gps_metadata"] == first_files[0]["embedded_gps_metadata"]


def test_add_embedded_gps_metadata_batches_uncached_eligible_records() -> None:
    """Batch extraction receives only capped eligible media in stable order."""

    first = _media_file_record()
    second = _media_file_record() | {
        "etag": "etag-2",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/DJI_0002.JPG",
    }
    ignored = _media_file_record() | {
        "extension": ".txt",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/notes.txt",
        "role": "sidecar",
    }
    batch_calls: list[list[str]] = []

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("multiple uncached media should use the batch loader")

    def batch_loader(
        bucket: str,
        keys: list[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert endpoint_url is None
        assert max_points == 12
        batch_calls.append(keys)
        return {key: {"points": [(-122.4, 38.5)], "altitude_samples": []} for key in keys}

    files = [ignored, first, second]
    add_embedded_gps_metadata(
        "ihv-cenic",
        files,
        settings=_extraction_settings(max_files=2),
        embedded_gps_loader=unexpected_loader,
        embedded_gps_batch_loader=batch_loader,
    )

    assert batch_calls == [[first["key"], second["key"]]]
    assert "embedded_gps_metadata" not in ignored
    assert first["embedded_gps_metadata"]["point_count"] == 1
    assert second["embedded_gps_metadata"]["point_count"] == 1


def test_record_owner_marks_only_supported_media_as_sidecar_satisfied() -> None:
    """Sidecar skip projection remains with the direct file-record owner."""

    media = _media_file_record()
    unsupported = _media_file_record() | {"extension": ".txt"}

    unsorted_embedded_gps_records.mark_embedded_gps_skipped_for_sidecars(
        [media, unsupported],
        sample_every=5,
    )

    assert media["embedded_gps_metadata"]["sample_every"] == 5
    assert "sidecar GPS points were parsed" in media["embedded_gps_metadata"]["reason"]
    assert "embedded_gps_metadata" not in unsupported


def test_unsorted_embedded_gps_cache_uses_direct_s3_get_and_put(monkeypatch) -> None:
    """S3 cache entries should reuse boto3 instead of starting AWS CLI subprocesses."""

    payload = {"metadata": {"parsed": True, "point_count": 2}}
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeS3Client:
        """Record direct cache operations while returning one cached payload."""

        def get_object(self, **kwargs: Any) -> dict[str, Any]:
            calls.append(("get_object", kwargs))
            content = json.dumps(payload).encode("utf-8")
            return {"Body": StreamingBody(BytesIO(content), len(content))}

        def put_object(self, **kwargs: Any) -> dict[str, Any]:
            calls.append(("put_object", kwargs))
            return {}

    def unexpected_artifact_io(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError(
            "S3 embedded-GPS cache I/O should not use artifact AWS CLI helpers"
        )

    monkeypatch.setattr(embedded_gps_cache_s3, "_s3_cache_client", FakeS3Client)
    monkeypatch.setattr(
        unsorted_embedded_gps_cache,
        "_read_json_report",
        unexpected_artifact_io,
    )
    monkeypatch.setattr(
        unsorted_embedded_gps_cache,
        "_write_json_report",
        unexpected_artifact_io,
    )
    cache_root = "s3://ihv-cenic/cache/embedded-gps"
    item = _media_file_record()

    metadata = unsorted_embedded_gps_cache.cached_unsorted_embedded_gps_metadata(
        cache_root,
        "ihv-cenic",
        item,
        max_points=12,
        sample_every=1,
    )
    unsorted_embedded_gps_cache.write_unsorted_embedded_gps_cache(
        cache_root,
        "ihv-cenic",
        item,
        {"parsed": True, "point_count": 3},
        max_points=12,
        sample_every=1,
    )

    assert metadata == payload["metadata"]
    assert [operation for operation, _kwargs in calls] == ["get_object", "put_object"]
    for _operation, kwargs in calls:
        assert kwargs["Bucket"] == "ihv-cenic"
        assert kwargs["Key"].startswith("cache/embedded-gps/unsorted/")
        assert kwargs["Key"].endswith(".json")
    put_kwargs = calls[1][1]
    assert put_kwargs["ContentType"] == "application/json"
    assert json.loads(put_kwargs["Body"]) == {"metadata": {"parsed": True, "point_count": 3}}


def test_unsorted_embedded_gps_direct_s3_cache_miss_is_best_effort(monkeypatch) -> None:
    """A direct-S3 missing key should remain an ordinary cache miss."""

    class MissingS3Client:
        """Return the standard S3 missing-key response."""

        def get_object(self, **_kwargs: Any) -> dict[str, Any]:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "missing"}},
                "GetObject",
            )

    monkeypatch.setattr(embedded_gps_cache_s3, "_s3_cache_client", MissingS3Client)

    assert (
        unsorted_embedded_gps_cache.cached_unsorted_embedded_gps_metadata(
            "s3://ihv-cenic/cache/embedded-gps",
            "ihv-cenic",
            _media_file_record(),
            max_points=12,
            sample_every=1,
        )
        is None
    )


def test_unsorted_embedded_gps_direct_s3_write_failure_is_best_effort(
    monkeypatch,
) -> None:
    """A direct-S3 write failure should not fail metadata extraction."""

    class FailingS3Client:
        """Return an S3 service failure for one cache write."""

        def put_object(self, **_kwargs: Any) -> dict[str, Any]:
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "denied"}},
                "PutObject",
            )

    monkeypatch.setattr(embedded_gps_cache_s3, "_s3_cache_client", FailingS3Client)

    unsorted_embedded_gps_cache.write_unsorted_embedded_gps_cache(
        "s3://ihv-cenic/cache/embedded-gps",
        "ihv-cenic",
        _media_file_record(),
        {"parsed": True, "point_count": 1},
        max_points=12,
        sample_every=1,
    )


def test_unsorted_embedded_gps_direct_s3_client_is_bounded_and_reused(
    monkeypatch,
) -> None:
    """The direct cache transport should cache one client with bounded request settings."""

    created: list[dict[str, Any]] = []
    client = object()

    def fake_boto3_client(service_name: str, **kwargs: Any) -> object:
        assert service_name == "s3"
        created.append(kwargs)
        return client

    monkeypatch.setattr(boto3, "client", fake_boto3_client)
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://rook-ceph-rgw-nautiluss3.rook")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-1")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT", "11")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS", "4")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS", "9")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE", "standard")
    embedded_gps_cache_s3._cached_s3_cache_client.cache_clear()

    try:
        assert embedded_gps_cache_s3._s3_cache_client() is client
        assert embedded_gps_cache_s3._s3_cache_client() is client
    finally:
        embedded_gps_cache_s3._cached_s3_cache_client.cache_clear()

    assert len(created) == 1
    assert created[0]["endpoint_url"] == "http://rook-ceph-rgw-nautiluss3.rook"
    assert created[0]["region_name"] == "us-west-1"
    config = created[0]["config"]
    assert config.connect_timeout == 7
    assert config.read_timeout == 11
    assert config.retries == {"max_attempts": 4, "mode": "standard"}
    assert config.max_pool_connections == 9
    assert config.s3 == {"addressing_style": "path"}


def test_add_embedded_gps_metadata_records_size_skip() -> None:
    """Oversized media should get an explanatory skipped metadata payload."""

    files = [_media_file_record() | {"size": 10_000}]

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("oversized media should not be loaded")

    add_embedded_gps_metadata(
        "ihv-cenic",
        files,
        settings=_extraction_settings(max_media_bytes=100, sample_every=5),
        embedded_gps_loader=unexpected_loader,
    )

    metadata = files[0]["embedded_gps_metadata"]
    assert metadata["parsed"] is False
    assert metadata["sample_every"] == 5
    assert metadata["reason"] == (
        "skipped embedded GPS extraction because media size exceeds "
        "max_embedded_gps_media_bytes"
    )


def test_unsorted_embedded_gps_exposes_only_orchestration_operations() -> None:
    """The unsorted coordinator should not re-export canonical GPS/cache helpers."""

    assert "EmbeddedGpsLoader" not in unsorted_embedded_gps.__dict__
    assert "EmbeddedGpsBatchLoader" not in unsorted_embedded_gps.__dict__
    assert "media_supports_embedded_gps" not in unsorted_embedded_gps.__dict__
    assert "cached_unsorted_embedded_gps_metadata" not in unsorted_embedded_gps.__dict__
    assert set(unsorted_embedded_gps.__all__) == {
        "UnsortedEmbeddedGpsSettings",
        "add_embedded_gps_metadata",
    }
    assert set(unsorted_embedded_gps_records.__all__) == {
        "eligible_embedded_gps_media",
        "extracted_embedded_gps_metadata",
        "mark_embedded_gps_skipped_for_sidecars",
        "oversized_embedded_gps_metadata",
    }
