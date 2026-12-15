"""Define unsorted per-set cache identity.

This module retains the unsorted intake cache key and schema. Intake callers use
``ingestion.storage.report_artifacts`` directly for best-effort local and S3 cache transport.
"""

from __future__ import annotations

import hashlib
import json
from typing import Protocol, Sequence

from ingestion.media.media_report_content_options import (
    MediaReportContentOptions as _MediaReportContentOptions,
    media_report_content_identity as _media_report_content_identity,
)
from ingestion.storage.report_artifacts import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
)
from ingestion.storage.s3_media_objects import S3MediaObject

# Bump when report semantics change, not only when the S3 object inventory changes.
UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 26


class UnsortedSetReportCacheOptions(_MediaReportContentOptions, Protocol):
    """Subset of unsorted intake options that affects per-set cache identity."""

    @property
    def sample_limit(self) -> int: ...

    @property
    def set_report_cache_root(self) -> str | None: ...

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
        boundary_revision: Revision of the boundary snapshot used for inspection.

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
            **_media_report_content_identity(config, boundary_revision=boundary_revision),
            "sorted_prefix": config.sorted_prefix,
            "sample_limit": config.sample_limit,
        },
        "schema_version": UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return _join_artifact_uri(config.set_report_cache_root, digest[:2], f"{digest}.json")


__all__ = [
    "UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
    "UnsortedSetReportCacheOptions",
    "unsorted_set_report_cache_path",
]
