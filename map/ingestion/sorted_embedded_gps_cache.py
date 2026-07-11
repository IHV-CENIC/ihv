"""Cache embedded GPS metadata for immutable sorted-media S3 objects."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.dagster_report_writers import (
    ArtifactLocation as _ArtifactLocation,
    is_s3_uri as _is_s3_uri,
    join_artifact_uri as _join_artifact_uri,
    read_json_report as _read_json_report,
    write_json_report as _write_json_report,
)


SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION = 5


def sorted_embedded_gps_cache_path(
    cache_root: str,
    bucket: str,
    item: Mapping[str, Any],
) -> _ArtifactLocation:
    """Return the stable per-object embedded GPS cache file path.

    Args:
        cache_root: Local directory or S3 URI used as the embedded GPS cache root.
        bucket: S3 bucket containing the immutable sorted media object.
        item: Media file record containing ``key``, ``etag``, and ``size`` values.

    Returns:
        Cache artifact location derived from bucket, key, ETag, size, and cache schema
        version.
    """

    key = "\0".join(
        (
            bucket,
            str(item.get("key") or ""),
            str(item.get("etag") or ""),
            str(item.get("size") or ""),
            f"schema_version={SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION}",
        )
    )
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return _join_artifact_uri(cache_root, f"{digest}.json")


def cached_sorted_embedded_gps_metadata(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Load cached embedded GPS metadata for one immutable S3 object.

    Args:
        cache_root: Local directory or S3 URI cache root. ``None`` disables cache reads.
        bucket: S3 bucket containing the media object.
        item: Media file record containing the object identity fields.

    Returns:
        Cached embedded GPS metadata, or ``None`` when the cache is disabled, absent,
        malformed, or unreadable.
    """

    if not cache_root:
        return None
    cache_path = sorted_embedded_gps_cache_path(cache_root, bucket, item)
    if not _is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = _read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("embedded_gps_metadata")
    return dict(metadata) if isinstance(metadata, Mapping) else None


def write_sorted_embedded_gps_cache(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
) -> None:
    """Persist embedded GPS metadata under a bucket/key/etag/size cache key.

    Args:
        cache_root: Local directory or S3 URI cache root. ``None`` disables cache writes.
        bucket: S3 bucket containing the media object.
        item: Media file record containing the object identity fields.
        metadata: Embedded GPS metadata to persist.
    """

    if not cache_root:
        return
    cache_path = sorted_embedded_gps_cache_path(cache_root, bucket, item)
    payload = {
        "bucket": bucket,
        "embedded_gps_metadata": dict(metadata),
        "etag": item.get("etag"),
        "key": item.get("key"),
        "schema_version": SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
        "size": item.get("size"),
    }
    try:
        _write_json_report(cache_path, payload)
    except (OSError, RuntimeError):
        return


__all__ = [
    "SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
    "cached_sorted_embedded_gps_metadata",
    "sorted_embedded_gps_cache_path",
    "write_sorted_embedded_gps_cache",
]
