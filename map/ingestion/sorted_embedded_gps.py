"""Embedded-GPS extraction helpers for sorted-media metadata reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    is_s3_uri,
    join_artifact_uri,
    read_json_report,
    write_json_report,
)
from map.ingestion.embedded_gps import (
    VIDEO_EXTENSIONS,
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    embedded_gps_summary as build_embedded_gps_summary,
    media_supports_embedded_gps,
    normalize_embedded_gps_result,
)
from map.ingestion.embedded_gps_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from map.ingestion.grouping_helpers import group_items_by_key


SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION = 4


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
        skip_metadata = _skipped_sorted_embedded_gps_metadata(
            representative,
            max_media_bytes=max_media_bytes,
            sample_every=sample_every,
        )
        if skip_metadata is not None:
            _attach_sorted_embedded_gps_metadata(group, skip_metadata)
            continue
        cached = _cached_sorted_embedded_gps_metadata(cache_root, bucket, representative)
        if cached is not None:
            _attach_sorted_embedded_gps_metadata(group, {**cached, "cache_status": "hit"})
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
        _attach_sorted_embedded_gps_metadata(group, metadata)
    if pending_batch and embedded_gps_batch_loader is not None:
        metadata_by_key = embedded_gps_batch_loader(
            bucket,
            [str(representative["key"]) for representative, _group in pending_batch],
            endpoint_url,
            max_points,
        )
        for representative, group in pending_batch:
            key = str(representative["key"])
            metadata = _sorted_embedded_gps_metadata_from_points(
                representative,
                metadata_by_key.get(key, []),
                sample_every=sample_every,
            )
            _write_sorted_embedded_gps_cache(cache_root, bucket, representative, metadata)
            if cache_root:
                metadata = {**metadata, "cache_status": "miss"}
            _attach_sorted_embedded_gps_metadata(group, metadata)
    return len(eligible)


def mark_sorted_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int,
) -> None:
    """Record why embedded GPS extraction was skipped for a sidecar-backed set."""

    reason = "skipped embedded GPS extraction because sidecar GPS points are authoritative"
    for item in files:
        extension = str(item.get("extension") or "")
        if item.get("role") != "media" or not media_supports_embedded_gps(extension):
            continue
        is_video = extension.lower() in VIDEO_EXTENSIONS
        item["embedded_gps_metadata"] = {
            **build_embedded_gps_summary([], parsed=False, reason=reason),
            "media_type": "video" if is_video else "image",
            "sample_every": sample_every if is_video else 1,
        }


def sorted_embedded_gps_cache_path(
    cache_root: str,
    bucket: str,
    item: Mapping[str, Any],
) -> ArtifactLocation:
    """Return the stable per-object embedded GPS cache file path."""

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
    return join_artifact_uri(cache_root, f"{digest}.json")


def sorted_embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return a sorted-run loader that keeps every requested video GPS sample."""

    def load_points(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> Mapping[str, Any]:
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
    ) -> dict[str, Mapping[str, Any]]:
        return load_s3_embedded_gps_metadata_batch(
            bucket,
            keys,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return load_points


def _attach_sorted_embedded_gps_metadata(
    group: Sequence[dict[str, Any]],
    metadata: Mapping[str, Any],
) -> None:
    """Attach representative embedded GPS metadata to a reuse group."""

    representative = group[0]
    representative["embedded_gps_metadata"] = dict(metadata)
    for item in group[1:]:
        item["embedded_gps_metadata"] = {
            **metadata,
            "reuse_reason": "reused embedded GPS extraction from same M3M capture",
            "reused_from_key": representative["key"],
        }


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

    skipped = _skipped_sorted_embedded_gps_metadata(
        item,
        max_media_bytes=max_media_bytes,
        sample_every=sample_every,
    )
    if skipped is not None:
        return skipped
    cached = _cached_sorted_embedded_gps_metadata(cache_root, bucket, item)
    if cached is not None:
        return {**cached, "cache_status": "hit"}
    result = embedded_gps_loader(
        bucket,
        str(item["key"]),
        endpoint_url,
        max_points,
    )
    metadata = _sorted_embedded_gps_metadata_from_points(
        item,
        result,
        sample_every=sample_every,
    )
    _write_sorted_embedded_gps_cache(cache_root, bucket, item, metadata)
    return {**metadata, "cache_status": "miss"} if cache_root else metadata


def _skipped_sorted_embedded_gps_metadata(
    item: Mapping[str, Any],
    *,
    max_media_bytes: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Return skip metadata when a media record is too large for extraction."""

    size = int(item.get("size") or 0)
    if max_media_bytes <= 0 or size <= max_media_bytes:
        return None
    return {
        **build_embedded_gps_summary(
            [],
            parsed=False,
            reason=(
                "skipped embedded GPS extraction because media size exceeds "
                "max_embedded_gps_media_bytes"
            ),
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }


def _sorted_embedded_gps_metadata_from_points(
    item: Mapping[str, Any],
    result: Any,
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Build embedded GPS metadata for extracted points from one media item."""

    payload = normalize_embedded_gps_result(result)
    points = payload["points"]
    altitudes = payload["altitudes"]
    return {
        **build_embedded_gps_summary(
            points,
            parsed=True,
            reason=None if points or altitudes else "no embedded GPS points extracted",
            altitudes=altitudes,
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }


def _sorted_embedded_gps_media_metadata(
    item: Mapping[str, Any],
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Return media-type fields for embedded GPS metadata."""

    extension = str(item.get("extension") or "")
    is_video = extension.lower() in VIDEO_EXTENSIONS
    return {
        "media_type": "video" if is_video else "image",
        "sample_every": sample_every if is_video else 1,
    }


def _cached_sorted_embedded_gps_metadata(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Load cached embedded GPS metadata for one immutable S3 object."""

    if not cache_root:
        return None
    cache_path = sorted_embedded_gps_cache_path(cache_root, bucket, item)
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("embedded_gps_metadata")
    return dict(metadata) if isinstance(metadata, Mapping) else None


def _write_sorted_embedded_gps_cache(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
) -> None:
    """Persist embedded GPS metadata under a bucket/key/etag/size cache key."""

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
        write_json_report(cache_path, payload)
    except (OSError, RuntimeError):
        return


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
