"""Per-set report cache helpers for unsorted media intake fan-out."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from map.ingestion.dagster_report_writers import (
    ArtifactLocation as _ArtifactLocation,
    is_s3_uri as _is_s3_uri,
    join_artifact_uri as _join_artifact_uri,
    read_json_report as _read_json_report,
    write_json_report as _write_json_report,
)
from map.ingestion.s3_scanner import SortedMediaObject

# Bump when report semantics change, not only when the S3 object inventory changes.
UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 12


class UnsortedSetReportCacheOptions(Protocol):
    """Subset of unsorted intake options that affects per-set cache identity."""

    block_kml_dir: str | None
    embedded_gps_max_points: int
    embedded_gps_sample_every: int
    extractor_local_root: str | None
    max_embedded_gps_files_per_set: int
    max_embedded_gps_media_bytes: int
    max_embedded_gps_sets: int
    max_extractor_output_bytes: int
    max_sidecar_bytes: int
    parse_embedded_gps_content: bool
    parse_sidecar_content: bool
    record_extractor_outputs: bool
    sample_limit: int
    set_report_cache_root: str | None
    skip_embedded_gps_when_sidecar_points: bool
    sorted_prefix: str


def unsorted_set_report_cache_path(
    config: UnsortedSetReportCacheOptions,
    relative_set_path: str,
    objects: Sequence[SortedMediaObject],
) -> _ArtifactLocation | None:
    """Build a cache path for one per-set unsorted intake report.

    Args:
        config: Unsorted intake options that define report cache identity.
        relative_set_path: Grouped unsorted set path relative to the unsorted prefix.
        objects: Current S3 inventory for the grouped set.

    Returns:
        Local or S3 cache object path, or ``None`` when set report caching is disabled.
    """

    if not config.set_report_cache_root:
        return None
    payload = {
        "relative_set_path": relative_set_path,
        "objects": [
            {
                "key": item.key,
                "etag": item.etag,
                "size": item.size,
                "last_modified": item.last_modified,
            }
            for item in sorted(objects, key=lambda value: value.key)
        ],
        "options": {
            "sorted_prefix": config.sorted_prefix,
            "sample_limit": config.sample_limit,
            "max_sidecar_bytes": config.max_sidecar_bytes,
            "parse_sidecar_content": config.parse_sidecar_content,
            "block_kml_dir": config.block_kml_dir,
            "parse_embedded_gps_content": config.parse_embedded_gps_content,
            "max_embedded_gps_files_per_set": config.max_embedded_gps_files_per_set,
            "max_embedded_gps_sets": config.max_embedded_gps_sets,
            "max_embedded_gps_media_bytes": config.max_embedded_gps_media_bytes,
            "embedded_gps_max_points": config.embedded_gps_max_points,
            "embedded_gps_sample_every": config.embedded_gps_sample_every,
            "skip_embedded_gps_when_sidecar_points": (
                config.skip_embedded_gps_when_sidecar_points
            ),
            "record_extractor_outputs": config.record_extractor_outputs,
            "extractor_local_root": config.extractor_local_root,
            "max_extractor_output_bytes": config.max_extractor_output_bytes,
        },
        "schema_version": UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return _join_artifact_uri(config.set_report_cache_root, digest[:2], f"{digest}.json")


def read_unsorted_set_report_cache(
    cache_path: _ArtifactLocation | None,
) -> dict[str, Any] | None:
    """Read a cached per-set unsorted report if present and valid.

    Args:
        cache_path: Local or S3 cache object path returned by
            :func:`unsorted_set_report_cache_path`.

    Returns:
        Cached report payload when present and readable; otherwise ``None``.
    """

    if cache_path is None:
        return None
    if not _is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = _read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def write_unsorted_set_report_cache(
    cache_path: _ArtifactLocation | None,
    report: Mapping[str, Any],
) -> None:
    """Write one per-set unsorted report cache entry on a best-effort basis.

    Args:
        cache_path: Local or S3 cache object path returned by
            :func:`unsorted_set_report_cache_path`.
        report: Per-set unsorted report payload to cache.
    """

    if cache_path is None:
        return
    try:
        _write_json_report(cache_path, dict(report))
    except (OSError, RuntimeError):
        return


__all__ = [
    "UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
    "UnsortedSetReportCacheOptions",
    "read_unsorted_set_report_cache",
    "unsorted_set_report_cache_path",
    "write_unsorted_set_report_cache",
]
