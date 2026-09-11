"""Define unsorted per-set cache identity and delegate optional JSON transport.

This module retains the unsorted intake cache key and raw payload contract;
``dagster_artifact_io`` owns best-effort local and S3 cache transport.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Protocol, Sequence

from ingestion.dagster.dagster_artifact_io import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
    read_optional_json_report as _read_optional_json_report,
    write_optional_json_report as _write_optional_json_report,
)
from ingestion.s3_media_objects import S3MediaObject

# Bump when report semantics change, not only when the S3 object inventory changes.
UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 23


class UnsortedSetReportCacheOptions(Protocol):
    """Subset of unsorted intake options that affects per-set cache identity."""

    @property
    def boundary_source(self) -> str | None: ...

    @property
    def embedded_gps_max_points(self) -> int: ...

    @property
    def embedded_gps_sample_every(self) -> int: ...

    @property
    def extractor_local_root(self) -> str | None: ...

    @property
    def max_embedded_gps_files_per_set(self) -> int: ...

    @property
    def max_embedded_gps_media_bytes(self) -> int: ...

    @property
    def max_embedded_gps_sets(self) -> int: ...

    @property
    def max_extractor_output_bytes(self) -> int: ...

    @property
    def max_sidecar_bytes(self) -> int: ...

    @property
    def parse_embedded_gps_content(self) -> bool: ...

    @property
    def parse_sidecar_content(self) -> bool: ...

    @property
    def record_extractor_outputs(self) -> bool: ...

    @property
    def sample_limit(self) -> int: ...

    @property
    def set_report_cache_root(self) -> str | None: ...

    @property
    def skip_embedded_gps_when_sidecar_points(self) -> bool: ...

    @property
    def sorted_prefix(self) -> str: ...


def unsorted_set_report_cache_path(
    config: UnsortedSetReportCacheOptions,
    relative_set_path: str,
    objects: Sequence[S3MediaObject],
    *,
    boundary_revision: str | None = None,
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
            "boundary_source": config.boundary_source,
            "boundary_revision": boundary_revision,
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

    return _read_optional_json_report(cache_path)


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

    _write_optional_json_report(cache_path, report)


__all__ = [
    "UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
    "UnsortedSetReportCacheOptions",
    "read_unsorted_set_report_cache",
    "unsorted_set_report_cache_path",
    "write_unsorted_set_report_cache",
]
