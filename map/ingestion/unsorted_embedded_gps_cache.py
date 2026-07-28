"""Cache embedded GPS metadata for mutable unsorted-intake media objects."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.dagster_artifact_io import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
    read_json_report as _read_json_report,
    write_json_report as _write_json_report,
)
from map.ingestion.s3_paths import is_s3_uri as _is_s3_uri

UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION = 6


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
        payload = _read_json_report(cache_path)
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
        _write_json_report(cache_path, {"metadata": dict(metadata)})
    except (OSError, RuntimeError):
        return


__all__ = [
    "UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
    "cached_unsorted_embedded_gps_metadata",
    "unsorted_embedded_gps_cache_path",
    "write_unsorted_embedded_gps_cache",
]
