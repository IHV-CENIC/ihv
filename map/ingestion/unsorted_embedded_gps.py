"""Embedded GPS attachment and caching for unsorted intake media records."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    is_s3_uri,
    join_artifact_uri,
    read_json_report,
    write_json_report,
)
from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    embedded_gps_summary as build_embedded_gps_summary,
    media_supports_embedded_gps,
    normalize_embedded_gps_result,
)

UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION = 6


def add_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_files: int,
    max_media_bytes: int,
    embedded_gps_loader: EmbeddedGpsLoader,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    sample_every: int = 1,
    cache_root: str | Path | None = None,
) -> None:
    """Attach embedded GPS metadata to up to ``max_files`` eligible media records.

    Args:
        bucket: S3 bucket that owns the unsorted media objects.
        files: Mutable file records from one grouped unsorted set.
        endpoint_url: Optional S3 endpoint passed through to the loader.
        max_points: Maximum GPS points to request per media object.
        max_files: Maximum eligible media records to inspect, or zero/negative for no cap.
        max_media_bytes: Skip media larger than this size when positive.
        embedded_gps_loader: Loader for one S3 object when batch loading is unavailable.
        embedded_gps_batch_loader: Optional batch loader for multiple uncached media files.
        sample_every: Video GPS sample cadence recorded on every metadata payload.
        cache_root: Optional local path or S3 URI used for per-object extraction cache.
    """

    remaining = None if max_files <= 0 else max(0, max_files)
    uncached_items: list[dict[str, Any]] = []
    for item in files:
        if remaining == 0:
            return
        if item.get("role") != "media":
            continue
        extension = str(item.get("extension") or "")
        if not media_supports_embedded_gps(extension):
            continue
        size = int(item.get("size") or 0)
        if max_media_bytes > 0 and size > max_media_bytes:
            item["embedded_gps_metadata"] = build_embedded_gps_summary(
                [],
                parsed=False,
                reason=(
                    "skipped embedded GPS extraction because media size exceeds "
                    "max_embedded_gps_media_bytes"
                ),
            )
            _annotate_embedded_gps_metadata(item["embedded_gps_metadata"], sample_every)
            if remaining is not None:
                remaining -= 1
            continue
        cached_metadata = _cached_embedded_gps_metadata(
            cache_root,
            bucket,
            item,
            max_points=max_points,
            sample_every=sample_every,
        )
        if cached_metadata is not None:
            item["embedded_gps_metadata"] = cached_metadata
            if remaining is not None:
                remaining -= 1
            continue
        uncached_items.append(item)
        if remaining is not None:
            remaining -= 1

    if embedded_gps_batch_loader is not None and len(uncached_items) > 1:
        results = embedded_gps_batch_loader(
            bucket,
            [str(item["key"]) for item in uncached_items],
            endpoint_url,
            max_points,
        )
        for item in uncached_items:
            _attach_embedded_gps_metadata(
                bucket,
                item,
                results.get(str(item["key"]), []),
                cache_root=cache_root,
                max_points=max_points,
                sample_every=sample_every,
            )
        return

    for item in uncached_items:
        points = embedded_gps_loader(bucket, str(item["key"]), endpoint_url, max_points)
        _attach_embedded_gps_metadata(
            bucket,
            item,
            points,
            cache_root=cache_root,
            max_points=max_points,
            sample_every=sample_every,
        )


def mark_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int = 1,
) -> None:
    """Annotate media files when sidecar GPS made embedded extraction unnecessary."""

    for item in files:
        if item.get("role") != "media":
            continue
        extension = str(item.get("extension") or "")
        if not media_supports_embedded_gps(extension):
            continue
        metadata = build_embedded_gps_summary(
            [],
            parsed=False,
            reason="skipped embedded GPS extraction because sidecar GPS points were parsed",
        )
        _annotate_embedded_gps_metadata(metadata, sample_every)
        item["embedded_gps_metadata"] = metadata


def _attach_embedded_gps_metadata(
    bucket: str,
    item: dict[str, Any],
    result: Any,
    *,
    cache_root: str | Path | None,
    max_points: int,
    sample_every: int,
) -> None:
    """Attach and optionally cache one embedded GPS metadata payload."""

    payload = normalize_embedded_gps_result(result)
    points = payload["points"]
    altitudes = payload["altitudes"]
    altitude_samples = payload["altitude_samples"]
    metadata = build_embedded_gps_summary(
        points,
        parsed=True,
        reason=None if points or altitudes else "no embedded GPS points extracted",
        altitudes=altitudes,
        altitude_samples=altitude_samples,
    )
    _annotate_embedded_gps_metadata(metadata, sample_every)
    item["embedded_gps_metadata"] = metadata
    _write_embedded_gps_cache(
        cache_root,
        bucket,
        item,
        metadata,
        max_points=max_points,
        sample_every=sample_every,
    )


def _annotate_embedded_gps_metadata(metadata: dict[str, Any], sample_every: int) -> None:
    """Record the sampling cadence used by embedded GPS extraction."""

    metadata["sample_every"] = sample_every


def _cached_embedded_gps_metadata(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Read cached embedded GPS metadata for one S3 object when available."""

    cache_path = _embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return None
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("metadata") if isinstance(payload, Mapping) else None
    return dict(metadata) if isinstance(metadata, Mapping) else None


def _write_embedded_gps_cache(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> None:
    """Write one embedded GPS cache entry on a best-effort basis."""

    cache_path = _embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return
    try:
        write_json_report(cache_path, {"metadata": dict(metadata)})
    except (OSError, RuntimeError):
        return


def _embedded_gps_cache_path(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> ArtifactLocation | None:
    """Build a stable cache path for one embedded GPS extraction result."""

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
    return join_artifact_uri(cache_root, "unsorted", digest[:2], f"{digest}.json")
