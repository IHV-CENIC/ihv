"""Coordinate embedded-GPS cache lookup and extraction for unsorted media.

Typed extraction limits plus single/batch loader dispatch live here. Cache identity and
local/S3 dispatch belong to ``unsorted_embedded_gps_cache``. Reusable direct-S3 transport
belongs to ``ingestion.media.gps_evidence.embedded_cache_s3``. Eligibility and file-record
metadata belong to ``unsorted_embedded_gps_records``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Any

from ingestion.media.gps_evidence.embedded import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
)
from ingestion.intake import unsorted_embedded_gps_records as _records
from ingestion.intake.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
    write_unsorted_embedded_gps_cache as _write_unsorted_embedded_gps_cache,
)


@dataclass(frozen=True)
class UnsortedEmbeddedGpsSettings:
    """Describe one bounded unsorted embedded-GPS extraction pass.

    Attributes:
        endpoint_url: Optional S3 endpoint passed through to loaders.
        max_points: Maximum GPS points requested per media object.
        max_files: Maximum eligible records inspected, or zero/negative for no cap.
        max_media_bytes: Positive per-object extraction size limit, or zero for no limit.
        sample_every: Video GPS sampling cadence recorded in file metadata and cache identity.
        cache_root: Optional local path or S3 URI for the per-object extraction cache.
    """

    endpoint_url: str | None
    max_points: int
    max_files: int
    max_media_bytes: int
    sample_every: int
    cache_root: str | Path | None


def add_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    settings: UnsortedEmbeddedGpsSettings,
    embedded_gps_loader: _EmbeddedGpsLoader,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
) -> None:
    """Attach embedded GPS metadata to one bounded set of eligible media records.

    Args:
        bucket: S3 bucket that owns the unsorted media objects.
        files: Mutable file records from one grouped unsorted set.
        settings: Extraction limits, sampling cadence, endpoint, and cache location.
        embedded_gps_loader: Loader for one S3 object when batch loading is unavailable.
        embedded_gps_batch_loader: Optional batch loader for multiple uncached media files.
    """

    uncached_items = _uncached_items(bucket, files, settings=settings)
    if embedded_gps_batch_loader is not None and len(uncached_items) > 1:
        _attach_batch_results(
            bucket,
            uncached_items,
            settings=settings,
            embedded_gps_batch_loader=embedded_gps_batch_loader,
        )
        return
    _attach_individual_results(
        bucket,
        uncached_items,
        settings=settings,
        embedded_gps_loader=embedded_gps_loader,
    )


def _uncached_items(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    settings: UnsortedEmbeddedGpsSettings,
) -> list[dict[str, Any]]:
    """Apply cap, size, and cache policy and return records requiring extraction."""

    remaining = None if settings.max_files <= 0 else max(0, settings.max_files)
    uncached_items: list[dict[str, Any]] = []
    for item in _records.eligible_embedded_gps_media(files):
        if remaining == 0:
            break
        cached_metadata = _cached_unsorted_embedded_gps_metadata(
            settings.cache_root,
            bucket,
            item,
            max_points=settings.max_points,
            sample_every=settings.sample_every,
        )
        size = int(item.get("size") or 0)
        if cached_metadata is not None:
            item["embedded_gps_metadata"] = cached_metadata
        elif settings.max_media_bytes > 0 and size > settings.max_media_bytes:
            item["embedded_gps_metadata"] = _records.oversized_embedded_gps_metadata(
                sample_every=settings.sample_every
            )
        else:
            uncached_items.append(item)
        if remaining is not None:
            remaining -= 1
    return uncached_items


def _attach_result(
    bucket: str,
    item: dict[str, Any],
    result: Any,
    *,
    settings: UnsortedEmbeddedGpsSettings,
) -> None:
    """Attach and optionally cache one embedded GPS metadata payload."""

    metadata = _records.extracted_embedded_gps_metadata(
        result,
        sample_every=settings.sample_every,
    )
    item["embedded_gps_metadata"] = metadata
    _write_unsorted_embedded_gps_cache(
        settings.cache_root,
        bucket,
        item,
        metadata,
        max_points=settings.max_points,
        sample_every=settings.sample_every,
    )


def _attach_batch_results(
    bucket: str,
    items: Sequence[dict[str, Any]],
    *,
    settings: UnsortedEmbeddedGpsSettings,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader,
) -> None:
    """Save completed batches so interrupted scans can reuse their cached results."""

    for batch in batched(items, 64):
        results = embedded_gps_batch_loader(
            bucket,
            [str(item["key"]) for item in batch],
            settings.endpoint_url,
            settings.max_points,
        )
        for item in batch:
            _attach_result(
                bucket,
                item,
                results.get(str(item["key"]), []),
                settings=settings,
            )


def _attach_individual_results(
    bucket: str,
    items: Sequence[dict[str, Any]],
    *,
    settings: UnsortedEmbeddedGpsSettings,
    embedded_gps_loader: _EmbeddedGpsLoader,
) -> None:
    """Load and attach uncached media results one object at a time."""

    for item in items:
        result = embedded_gps_loader(
            bucket,
            str(item["key"]),
            settings.endpoint_url,
            settings.max_points,
        )
        _attach_result(bucket, item, result, settings=settings)


__all__ = [
    "UnsortedEmbeddedGpsSettings",
    "add_embedded_gps_metadata",
]
