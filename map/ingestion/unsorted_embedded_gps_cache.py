"""Cache embedded GPS metadata for mutable unsorted-intake media objects."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from map.ingestion.dagster_artifact_io import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
    read_json_report as _read_json_report,
    write_json_report as _write_json_report,
)
from map.ingestion.s3_paths import is_s3_uri as _is_s3_uri
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri

UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION = 6
_S3_CACHE_MISSING_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_DEFAULT_S3_CONNECT_TIMEOUT_SECONDS = 5
_DEFAULT_S3_READ_TIMEOUT_SECONDS = 30
_DEFAULT_S3_MAX_ATTEMPTS = 5
_DEFAULT_S3_POOL_CONNECTIONS = 16


def unsorted_embedded_gps_cache_path(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> _ArtifactLocation | None:
    """Build a stable cache path for one unsorted embedded-GPS extraction.

    Args:
        cache_root: Local directory or S3 URI used as the cache root. ``None`` disables
            caching.
        bucket: S3 bucket containing the unsorted media object.
        item: Media record containing object identity and freshness fields.
        max_points: Extraction point limit included in the cache identity.
        sample_every: Video sample cadence included in the cache identity.

    Returns:
        Cache artifact location, or ``None`` when caching is disabled.
    """

    if not cache_root:
        return None
    payload = {
        "bucket": bucket,
        "key": item.get("key"),
        "etag": item.get("etag"),
        "size": item.get("size"),
        "last_modified": item.get("last_modified"),
        "max_points": max_points,
        "sample_every": sample_every,
        "schema_version": UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return _join_artifact_uri(cache_root, "unsorted", digest[:2], f"{digest}.json")


def cached_unsorted_embedded_gps_metadata(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Read cached embedded-GPS metadata for one unsorted media object.

    Args:
        cache_root: Local directory or S3 URI used as the cache root.
        bucket: S3 bucket containing the media object.
        item: Media record containing object identity and freshness fields.
        max_points: Extraction point limit used to derive the cache identity.
        sample_every: Video sample cadence used to derive the cache identity.

    Returns:
        Cached metadata, or ``None`` when the cache is disabled, absent, malformed, or
        unreadable.
    """

    cache_path = unsorted_embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return None
    if not _is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = _read_cache_payload(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("metadata") if isinstance(payload, Mapping) else None
    return dict(metadata) if isinstance(metadata, Mapping) else None


def write_unsorted_embedded_gps_cache(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> None:
    """Persist one unsorted embedded-GPS metadata cache entry best-effort.

    Args:
        cache_root: Local directory or S3 URI used as the cache root.
        bucket: S3 bucket containing the media object.
        item: Media record containing object identity and freshness fields.
        metadata: Embedded-GPS metadata to persist.
        max_points: Extraction point limit used to derive the cache identity.
        sample_every: Video sample cadence used to derive the cache identity.
    """

    cache_path = unsorted_embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return
    try:
        _write_cache_payload(cache_path, {"metadata": dict(metadata)})
    except (OSError, RuntimeError):
        return


def _read_cache_payload(location: _ArtifactLocation) -> dict[str, Any] | None:
    """Read one local or direct-S3 cache payload without starting an AWS CLI process."""

    if not _is_s3_uri(location):
        return _read_json_report(location)
    bucket, key = _parse_cache_s3_uri(str(location))
    client = _s3_cache_client()
    from botocore.exceptions import BotoCoreError, ClientError

    body: Any = None
    try:
        response = client.get_object(Bucket=bucket, Key=key)
        body = response.get("Body")
        if body is None or not hasattr(body, "read"):
            raise RuntimeError(f"embedded-GPS cache response has no body: {location}")
        content = body.read()
    except ClientError as exc:
        error_code = str(exc.response.get("Error", {}).get("Code") or "")
        if error_code in _S3_CACHE_MISSING_CODES:
            return None
        raise RuntimeError(f"embedded-GPS cache read failed for {location}: {exc}") from exc
    except BotoCoreError as exc:
        raise RuntimeError(f"embedded-GPS cache read failed for {location}: {exc}") from exc
    finally:
        close = getattr(body, "close", None)
        if callable(close):
            close()
    payload = json.loads(content)
    return dict(payload) if isinstance(payload, Mapping) else None


def _write_cache_payload(
    location: _ArtifactLocation,
    payload: Mapping[str, Any],
) -> None:
    """Write one local or direct-S3 cache payload without starting an AWS CLI process."""

    if not _is_s3_uri(location):
        _write_json_report(location, payload)
        return
    bucket, key = _parse_cache_s3_uri(str(location))
    body = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        _s3_cache_client().put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType="application/json",
        )
    except (BotoCoreError, ClientError) as exc:
        raise RuntimeError(f"embedded-GPS cache write failed for {location}: {exc}") from exc


def _parse_cache_s3_uri(uri: str) -> tuple[str, str]:
    """Parse one cache object URI and retain best-effort cache error handling."""

    try:
        bucket, key = _parse_s3_uri(uri)
    except ValueError as exc:
        raise RuntimeError(f"invalid embedded-GPS cache URI: {uri}") from exc
    if not key:
        raise RuntimeError(f"embedded-GPS cache URI has no object key: {uri}")
    return bucket, key


def _s3_cache_client() -> Any:
    """Return a reusable boto3 client with bounded cache request settings."""

    return _cached_s3_cache_client(
        os.environ.get("S3_ENDPOINT_URL") or None,
        os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT",
            _DEFAULT_S3_CONNECT_TIMEOUT_SECONDS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT",
            _DEFAULT_S3_READ_TIMEOUT_SECONDS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS",
            _DEFAULT_S3_MAX_ATTEMPTS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS",
            _DEFAULT_S3_POOL_CONNECTIONS,
        ),
        os.environ.get("MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE", "adaptive"),
    )


@lru_cache(maxsize=8)
def _cached_s3_cache_client(
    endpoint_url: str | None,
    region_name: str,
    connect_timeout: int,
    read_timeout: int,
    max_attempts: int,
    max_pool_connections: int,
    retry_mode: str,
) -> Any:
    """Build one reusable direct-S3 client for a resolved cache configuration."""

    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region_name,
        config=Config(
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            retries={"max_attempts": max_attempts, "mode": retry_mode},
            max_pool_connections=max_pool_connections,
            s3={"addressing_style": "path"},
        ),
    )


def _positive_int_env(name: str, default: int) -> int:
    """Return a positive cache-client setting or its bounded default."""

    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


__all__ = [
    "UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
    "cached_unsorted_embedded_gps_metadata",
    "unsorted_embedded_gps_cache_path",
    "write_unsorted_embedded_gps_cache",
]
