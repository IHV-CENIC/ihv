"""Embedded-GPS extraction helpers for sorted-media metadata reports."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Mapping, Sequence, cast

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    EmbeddedGpsResult,
    media_supports_embedded_gps,
)
from map.ingestion.embedded_gps_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from map.ingestion.grouping_helpers import group_items_by_key
from map.ingestion.sorted_embedded_gps_cache import (
    cached_sorted_embedded_gps_metadata,
    write_sorted_embedded_gps_cache,
)
from map.ingestion.sorted_embedded_gps_payload import (
    attach_sorted_embedded_gps_metadata,
    build_skipped_sorted_embedded_gps_metadata,
    build_sorted_embedded_gps_metadata_from_points,
)


def add_sorted_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_files: int,
    max_media_bytes: int,
    sample_every: int,
    cache_root: str | None,
    embedded_gps_loader: EmbeddedGpsLoader,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
) -> int:
    """Attach embedded GPS metadata to every eligible sorted media record."""

    eligible = [
        item
        for item in files
        if item.get("role") == "media"
        and media_supports_embedded_gps(str(item.get("extension") or ""))
    ]
    if max_files > 0:
        eligible = eligible[:max_files]
    pending_batch: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for _reuse_key, group in group_items_by_key(eligible, _embedded_gps_reuse_key):
        representative = group[0]
        skip_metadata = build_skipped_sorted_embedded_gps_metadata(
            representative,
            max_media_bytes=max_media_bytes,
            sample_every=sample_every,
        )
        if skip_metadata is not None:
            attach_sorted_embedded_gps_metadata(group, skip_metadata)
            continue
        cached = cached_sorted_embedded_gps_metadata(cache_root, bucket, representative)
        if cached is not None:
            attach_sorted_embedded_gps_metadata(group, {**cached, "cache_status": "hit"})
            continue
        if embedded_gps_batch_loader is not None:
            pending_batch.append((representative, group))
            continue
        metadata = _extract_sorted_embedded_gps_metadata(
            bucket,
            representative,
            endpoint_url=endpoint_url,
            max_points=max_points,
            max_media_bytes=max_media_bytes,
            sample_every=sample_every,
            cache_root=cache_root,
            embedded_gps_loader=embedded_gps_loader,
        )
        attach_sorted_embedded_gps_metadata(group, metadata)
    if pending_batch and embedded_gps_batch_loader is not None:
        metadata_by_key = embedded_gps_batch_loader(
            bucket,
            [str(representative["key"]) for representative, _group in pending_batch],
            endpoint_url,
            max_points,
        )
        for representative, group in pending_batch:
            key = str(representative["key"])
            metadata = build_sorted_embedded_gps_metadata_from_points(
                representative,
                metadata_by_key.get(key, []),
                sample_every=sample_every,
            )
            write_sorted_embedded_gps_cache(cache_root, bucket, representative, metadata)
            if cache_root:
                metadata = {**metadata, "cache_status": "miss"}
            attach_sorted_embedded_gps_metadata(group, metadata)
    return len(eligible)


def sorted_embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return a sorted-run loader that keeps every requested video GPS sample."""

    def load_points(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> EmbeddedGpsResult:
        return load_s3_embedded_gps_metadata(
            bucket,
            key,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return load_points


def sorted_embedded_gps_batch_loader(sample_every: int) -> EmbeddedGpsBatchLoader:
    """Return a sorted-run batch loader for one set's selected media files."""

    def load_points(
        bucket: str,
        keys: Sequence[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, EmbeddedGpsResult]:
        return cast(
            dict[str, EmbeddedGpsResult],
            load_s3_embedded_gps_metadata_batch(
                bucket,
                keys,
                endpoint_url,
                max_points,
                sample_every=sample_every,
            ),
        )

    return load_points


def _extract_sorted_embedded_gps_metadata(
    bucket: str,
    item: Mapping[str, Any],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_media_bytes: int,
    sample_every: int,
    cache_root: str | None,
    embedded_gps_loader: EmbeddedGpsLoader,
) -> dict[str, Any]:
    """Extract or skip embedded GPS metadata for one sorted media record."""

    skipped = build_skipped_sorted_embedded_gps_metadata(
        item,
        max_media_bytes=max_media_bytes,
        sample_every=sample_every,
    )
    if skipped is not None:
        return skipped
    cached = cached_sorted_embedded_gps_metadata(cache_root, bucket, item)
    if cached is not None:
        return {**cached, "cache_status": "hit"}
    result = embedded_gps_loader(
        bucket,
        str(item["key"]),
        endpoint_url,
        max_points,
    )
    metadata = build_sorted_embedded_gps_metadata_from_points(
        item,
        result,
        sample_every=sample_every,
    )
    write_sorted_embedded_gps_cache(cache_root, bucket, item, metadata)
    return {**metadata, "cache_status": "miss"} if cache_root else metadata


def _embedded_gps_reuse_key(item: Mapping[str, Any]) -> str:
    """Group M3M multispectral bands that share one capture coordinate."""

    relative_path = str(item.get("relative_path") or item.get("key") or "")
    extension = str(item.get("extension") or "").lower()
    if extension not in {".tif", ".tiff"}:
        return relative_path
    path = Path(relative_path)
    normalized_stem = re.sub(
        r"_MS_(?:G|R|RE|NIR)$",
        "_MS",
        path.stem,
        flags=re.IGNORECASE,
    )
    if normalized_stem == path.stem:
        return relative_path
    return str(path.with_name(f"{normalized_stem}{extension}"))


__all__ = [
    "add_sorted_embedded_gps_metadata",
    "sorted_embedded_gps_batch_loader",
    "sorted_embedded_gps_loader",
]
