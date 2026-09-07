"""Define sorted per-set cache identity and delegate optional JSON transport.

This module retains the sorted metadata cache key and wrapped-report contract;
``dagster_artifact_io`` owns best-effort local and S3 cache transport.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Protocol, Sequence

from map.ingestion.dagster_artifact_io import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
    read_optional_json_report as _read_optional_json_report,
    write_optional_json_report as _write_optional_json_report,
)
from map.ingestion.s3_media_objects import S3MediaObject


# Bump when report semantics change, not only when the S3 object inventory changes.
SORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 19


class SortedSetReportCacheOptions(Protocol):
    """Subset of metadata-report options that affects per-set cache identity."""

    @property
    def uri(self) -> str: ...

    @property
    def boundary_source(self) -> str | None: ...

    @property
    def embedded_gps_cache_root(self) -> str | None: ...

    @property
    def embedded_gps_max_points(self) -> int: ...

    @property
    def embedded_gps_sample_every(self) -> int: ...

    @property
    def extractor_local_root(self) -> str | None: ...

    @property
    def extractor_s3_temp_root(self) -> str | None: ...

    @property
    def exclude_derivative_outputs(self) -> bool: ...

    @property
    def max_extractor_input_bytes(self) -> int: ...

    @property
    def extractor_workers(self) -> int: ...

    @property
    def max_extractor_media_files(self) -> int: ...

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
    def set_report_cache_root(self) -> str | None: ...

    @property
    def skip_embedded_gps_when_sidecar_points(self) -> bool: ...


def cached_sorted_set_metadata_report(
    config: SortedSetReportCacheOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[S3MediaObject],
    *,
    boundary_revision: str | None = None,
) -> dict[str, Any] | None:
    """Load a cached per-set report when the inventory signature is unchanged.

    Args:
        config: Sorted metadata report options that define cache identity.
        bucket: S3 bucket that owns the sorted media objects.
        sorted_prefix: Normalized sorted media prefix under the bucket.
        relative_parent: Set path relative to ``sorted_prefix``.
        objects: Current S3 inventory for the set.

    Returns:
        Cached report payload when the cache entry exists and is readable; otherwise ``None``.
    """

    cache_path = sorted_set_report_cache_path(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        boundary_revision=boundary_revision,
    )
    payload = _read_optional_json_report(cache_path)
    if payload is None:
        return None
    report = payload.get("report")
    return dict(report) if isinstance(report, Mapping) else None


def write_sorted_set_metadata_report_cache(
    config: SortedSetReportCacheOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[S3MediaObject],
    report: Mapping[str, Any],
    *,
    boundary_revision: str | None = None,
) -> None:
    """Persist one sorted-set report under its inventory and option signature.

    Cache writes are best effort so report generation can continue when a local or S3 cache
    backend is temporarily unavailable.

    Args:
        config: Sorted metadata report options that define cache identity.
        bucket: S3 bucket that owns the sorted media objects.
        sorted_prefix: Normalized sorted media prefix under the bucket.
        relative_parent: Set path relative to ``sorted_prefix``.
        objects: Current S3 inventory for the set.
        report: Per-set metadata report to cache.
    """

    cache_path = sorted_set_report_cache_path(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        boundary_revision=boundary_revision,
    )
    _write_optional_json_report(
        cache_path,
        {
            "report": dict(report),
            "signature": sorted_set_report_signature_payload(
                config,
                bucket,
                sorted_prefix,
                relative_parent,
                objects,
                boundary_revision=boundary_revision,
            ),
        },
    )


def sorted_set_report_cache_path(
    config: SortedSetReportCacheOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[S3MediaObject],
    *,
    boundary_revision: str | None = None,
) -> _ArtifactLocation | None:
    """Return the per-set report cache path for the current inventory signature.

    Args:
        config: Sorted metadata report options that include the cache root.
        bucket: S3 bucket that owns the sorted media objects.
        sorted_prefix: Normalized sorted media prefix under the bucket.
        relative_parent: Set path relative to ``sorted_prefix``.
        objects: Current S3 inventory for the set.

    Returns:
        Local or S3 cache object path, or ``None`` when set report caching is disabled.
    """

    if not config.set_report_cache_root:
        return None
    signature = sorted_set_report_signature_payload(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        boundary_revision=boundary_revision,
    )
    digest = hashlib.sha256(json.dumps(signature, sort_keys=True).encode("utf-8")).hexdigest()
    return _join_artifact_uri(config.set_report_cache_root, f"{digest}.json")


def sorted_set_report_signature_payload(
    config: SortedSetReportCacheOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[S3MediaObject],
    *,
    boundary_revision: str | None = None,
) -> dict[str, Any]:
    """Build the stable cache signature for one sorted-media set report.

    Args:
        config: Sorted metadata report options that affect extraction and report contents.
        bucket: S3 bucket that owns the sorted media objects.
        sorted_prefix: Normalized sorted media prefix under the bucket.
        relative_parent: Set path relative to ``sorted_prefix``.
        objects: Current S3 inventory for the set.

    Returns:
        JSON-serializable signature payload used to derive the cache key.
    """

    return {
        "bucket": bucket,
        "objects": [
            {
                "etag": item.etag,
                "key": item.key,
                "size": item.size,
            }
            for item in sorted(objects, key=lambda item: item.key)
        ],
        "options": {
            "boundary_source": config.boundary_source,
            "boundary_revision": boundary_revision,
            "embedded_gps_cache_root": config.embedded_gps_cache_root,
            "embedded_gps_max_points": config.embedded_gps_max_points,
            "embedded_gps_sample_every": config.embedded_gps_sample_every,
            "extractor_local_root": config.extractor_local_root,
            "extractor_s3_temp_root": config.extractor_s3_temp_root,
            "exclude_derivative_outputs": config.exclude_derivative_outputs,
            "max_extractor_input_bytes": config.max_extractor_input_bytes,
            "extractor_workers": config.extractor_workers,
            "max_extractor_media_files": config.max_extractor_media_files,
            "max_embedded_gps_files_per_set": config.max_embedded_gps_files_per_set,
            "max_embedded_gps_media_bytes": config.max_embedded_gps_media_bytes,
            "max_embedded_gps_sets": config.max_embedded_gps_sets,
            "max_extractor_output_bytes": config.max_extractor_output_bytes,
            "max_sidecar_bytes": config.max_sidecar_bytes,
            "parse_embedded_gps_content": config.parse_embedded_gps_content,
            "parse_sidecar_content": config.parse_sidecar_content,
            "record_extractor_outputs": config.record_extractor_outputs,
            "skip_embedded_gps_when_sidecar_points": (
                config.skip_embedded_gps_when_sidecar_points
            ),
        },
        "relative_set_path": relative_parent,
        "sorted_prefix": sorted_prefix,
        "uri": config.uri,
        "version": SORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    }


__all__ = [
    "SORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
    "SortedSetReportCacheOptions",
    "cached_sorted_set_metadata_report",
    "sorted_set_report_cache_path",
    "sorted_set_report_signature_payload",
    "write_sorted_set_metadata_report_cache",
]
