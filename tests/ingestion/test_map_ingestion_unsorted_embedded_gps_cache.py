"""Tests for unsorted embedded GPS cache and direct S3 transport owners."""

from __future__ import annotations

from io import BytesIO
import json
import threading
from typing import Any

import boto3
from botocore.exceptions import ClientError
from botocore.response import StreamingBody

from ingestion.media.gps_evidence import embedded_cache_s3 as embedded_gps_cache_s3
from ingestion.intake import unsorted_embedded_gps_cache
from ingestion.storage import s3_clients
from ingestion.intake.unsorted_embedded_gps_cache import (
    UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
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


def test_unsorted_embedded_gps_cache_exposes_only_cache_operations() -> None:
    """The cache owner should not re-export artifact or direct-S3 implementation helpers."""
    assert UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION == 7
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

    monkeypatch.setattr(embedded_gps_cache_s3, "s3_client", lambda _profile: FakeS3Client())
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

    monkeypatch.setattr(embedded_gps_cache_s3, "s3_client", lambda _profile: MissingS3Client())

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

    monkeypatch.setattr(embedded_gps_cache_s3, "s3_client", lambda _profile: FailingS3Client())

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

    class CacheClient:
        """Return one stored cache payload for each read."""

        def get_object(self, **_kwargs: Any) -> dict[str, Any]:
            return {"Body": StreamingBody(BytesIO(b'{"parsed": true}'), 16)}

    def fake_boto3_client(service_name: str, **kwargs: Any) -> object:
        assert service_name == "s3"
        created.append(kwargs)
        return CacheClient()

    monkeypatch.setattr(boto3, "client", fake_boto3_client)
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://rook-ceph-rgw-nautiluss3.rook")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-1")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT", "11")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS", "4")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS", "9")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE", "standard")
    monkeypatch.setattr(s3_clients, "_THREAD_LOCAL", threading.local())

    for _ in range(2):
        assert embedded_gps_cache_s3.read_s3_cache_payload(
            "s3://ihv-cenic/cache/one.json"
        ) == {"parsed": True}

    assert len(created) == 1
    assert created[0]["endpoint_url"] == "http://rook-ceph-rgw-nautiluss3.rook"
    assert created[0]["region_name"] == "us-west-1"
    config = created[0]["config"]
    assert config.connect_timeout == 7
    assert config.read_timeout == 11
    assert config.retries == {"max_attempts": 4, "mode": "standard"}
    assert config.max_pool_connections == 9
    assert config.s3 == {"addressing_style": "path"}
