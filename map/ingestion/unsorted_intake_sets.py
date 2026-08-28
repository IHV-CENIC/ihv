"""Own grouped batch assembly for unsorted intake set planning.

``SetRecordOptions``, ``build_set_records``, and ``is_intake_object`` are the
public batching operations. Per-set metadata, GPS, spatial, and sorting work
lives in :mod:`map.ingestion.unsorted_intake_set_records`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from map.ingestion.grouping_helpers import (
    group_items_by_key as _group_items_by_key,
)
from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
)
from map.ingestion.extractor_recording_config import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
)
from map.ingestion.metadata_file_contracts import SidecarLoader as _SidecarLoader
from map.ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from map.ingestion.spatial_kml import SpatialBoundaryPolygons as _SpatialBoundaryPolygons
from map.ingestion.unsorted_intake_grouping import (
    group_path as _group_path,
)
from map.ingestion.unsorted_intake_set_records import build_set_record as _build_set_record
from scripts.s3_object_metadata import (
    is_scannable_s3_object_key as _is_scannable_s3_object_key,
)
from scripts.nextcloud_temp_files import (
    is_nextcloud_temporary_file as _is_nextcloud_temporary_file,
)

__all__ = [
    "SetRecordOptions",
    "build_set_records",
    "is_intake_object",
]


@dataclass(frozen=True)
class SetRecordOptions:
    """Settings shared by batch iteration and per-set record construction.

    The immutable payload keeps listing-derived limits and injected extraction
    dependencies identical for every set in one intake report.
    """

    sorted_prefix: str
    sample_limit: int
    max_sets: int | None
    endpoint_url: str | None
    max_sidecar_bytes: int
    parse_sidecar_content: bool
    sidecar_loader: _SidecarLoader
    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_loader: _EmbeddedGpsLoader | None
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None
    embedded_gps_sample_every: int = 1
    skip_embedded_gps_when_sidecar_points: bool = True
    embedded_gps_cache_root: str | None = None
    extractor_output_config: _ExtractorOutputConfig | None = None
    extractor_workers: int = 1
    spatial_boundaries: _SpatialBoundaryPolygons | None = None
    boundary_source: str | None = None


def build_set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[_S3MediaObject],
    *,
    options: SetRecordOptions,
) -> list[dict[str, Any]]:
    """Build serialized records for each grouped unsorted media set.

    Args:
        bucket: S3 bucket containing the unsorted source objects.
        unsorted_prefix: Source prefix used to retain original set locations.
        objects: Listed objects to group into capture sets.
        options: Shared construction settings and bounded processing limits.

    Returns:
        Complete independently analyzed set records. Report-level grouping later
        combines loose single-block source media across partial reports.
    """
    groups = _group_objects(objects)
    if options.max_sets is not None:
        groups = groups[: options.max_sets]
    records: list[dict[str, Any]] = []
    embedded_sets_used = 0
    for relative_set_path, members in groups:
        embedded_allowed = options.parse_embedded_gps_content and (
            options.max_embedded_gps_sets <= 0
            or embedded_sets_used < options.max_embedded_gps_sets
        )
        record = _build_set_record(
            bucket,
            unsorted_prefix,
            relative_set_path,
            members,
            options=options,
            parse_embedded_gps_content=embedded_allowed,
        )
        embedded_summary = record["extracted_metadata"].get("embedded_gps_summary")
        if (
            isinstance(embedded_summary, dict)
            and int(embedded_summary.get("media_file_count") or 0) > 0
        ):
            embedded_sets_used += 1
        records.append(record)
    return records


def _group_objects(
    objects: Iterable[_S3MediaObject],
) -> list[tuple[str, list[_S3MediaObject]]]:
    """Group unsorted objects into logical capture sets keyed by relative path.

    Args:
        objects: Unsorted S3 objects with paths relative to the intake prefix.

    Returns:
        Deterministically grouped relative paths and their member objects.
    """
    return _group_items_by_key(objects, lambda item: _group_path(item.relative_path))


def is_intake_object(payload: Mapping[str, Any]) -> bool:
    """Return whether an S3 inventory payload is a meaningful intake object.

    Args:
        payload: Raw S3 object inventory entry.

    Returns:
        ``True`` when the entry has a non-empty key and is not a placeholder.
    """
    key = payload.get("Key")
    return _is_scannable_s3_object_key(key) and not _is_nextcloud_temporary_file(str(key))
