"""Build one fully enriched unsorted-intake set record.

This module owns per-set file extraction, GPS enrichment, spatial assignment,
and sorting-candidate construction. Grouping and bounded batch iteration remain
in :mod:`map.ingestion.unsorted_intake_sets`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, Sequence

from map.ingestion.extractor_recording import (
    attach_extractor_outputs as _attach_extractor_outputs,
)
from map.ingestion.gps_metadata_summary import (
    embedded_gps_points as _embedded_gps_points,
    set_altitude_summary as _set_altitude_summary,
    sidecar_gps_points as _sidecar_gps_points,
)
from map.ingestion.grouping_helpers import latest_timestamp as _latest_timestamp
from map.ingestion.s3_scanner import SortedMediaObject as _SortedMediaObject
from map.ingestion.spatial_assignment import (
    assign_points_to_block as _assign_points_to_block,
    candidate_block_id_for_assignment as _candidate_block_id_for_assignment,
)
from map.ingestion.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from map.ingestion.spatial_geometry import build_capture_geometry as _build_capture_geometry
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.split_candidates import build_split_candidate as _build_split_candidate
from map.ingestion.unsorted_embedded_gps import (
    add_embedded_gps_metadata as _add_embedded_gps_metadata,
    mark_embedded_gps_skipped_for_sidecars as _mark_embedded_gps_skipped_for_sidecars,
)
from map.ingestion.unsorted_intake_extracted_metadata import (
    build_extracted_metadata as _build_extracted_metadata,
)
from map.ingestion.unsorted_intake_i360 import (
    annotate_i360_lrv_sidecars as _annotate_i360_lrv_sidecars,
)
from map.ingestion.unsorted_intake_metadata import (
    classification as _classify_unsorted_files,
    file_record as _file_record,
)
from map.ingestion.unsorted_intake_paths import (
    capture_date_for_set as _capture_date_for_set,
    set_id_for_path as _set_id_for_path,
    set_name_from_path as _set_name_from_path,
    source_from_path as _source_from_path,
)
from map.ingestion.unsorted_sorting_candidate import (
    build_sorting_candidate as _build_sorting_candidate,
)

if TYPE_CHECKING:
    from map.ingestion.unsorted_intake_sets import SetRecordOptions


def build_set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[_SortedMediaObject],
    *,
    options: SetRecordOptions,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Build one unsorted media set record with metadata and sorting evidence.

    Args:
        bucket: S3 bucket containing the unsorted source objects.
        unsorted_prefix: Source prefix used to retain the set's original location.
        relative_set_path: Grouped capture-set path relative to ``unsorted_prefix``.
        members: S3 objects belonging to the selected set.
        options: Shared set-record settings prepared by the intake report owner.
        parse_embedded_gps_content: Whether this set is within the bounded embedded-GPS budget.

    Returns:
        A complete report record with files, extracted metadata, and a sorting candidate.
    """

    members = sorted(members, key=lambda item: item.key)
    extractor_config = options.extractor_output_config
    defer_extractor_outputs = bool(
        extractor_config is not None
        and extractor_config.enabled
        and options.extractor_workers > 1
    )
    record_extractor_config = (
        replace(extractor_config, enabled=False)
        if defer_extractor_outputs and extractor_config is not None
        else extractor_config
    )
    files = [
        _file_record(
            bucket,
            member,
            endpoint_url=options.endpoint_url,
            max_sidecar_bytes=options.max_sidecar_bytes,
            parse_sidecar_content=options.parse_sidecar_content,
            sidecar_loader=options.sidecar_loader,
            extractor_output_config=record_extractor_config,
        )
        for member in members
    ]
    if defer_extractor_outputs and extractor_config is not None:
        _attach_extractor_outputs(
            bucket,
            files,
            config=extractor_config,
            workers=options.extractor_workers,
        )
    _annotate_i360_lrv_sidecars(files)
    sidecar_points = _sidecar_gps_points(files)
    if (
        parse_embedded_gps_content
        and options.embedded_gps_loader is not None
        and (not sidecar_points or not options.skip_embedded_gps_when_sidecar_points)
    ):
        _add_embedded_gps_metadata(
            bucket,
            files,
            endpoint_url=options.endpoint_url,
            max_points=options.embedded_gps_max_points,
            max_files=options.max_embedded_gps_files_per_set,
            max_media_bytes=options.max_embedded_gps_media_bytes,
            embedded_gps_loader=options.embedded_gps_loader,
            embedded_gps_batch_loader=options.embedded_gps_batch_loader,
            sample_every=options.embedded_gps_sample_every,
            cache_root=options.embedded_gps_cache_root,
        )
    elif (
        parse_embedded_gps_content
        and sidecar_points
        and options.skip_embedded_gps_when_sidecar_points
    ):
        _mark_embedded_gps_skipped_for_sidecars(
            files,
            sample_every=options.embedded_gps_sample_every,
        )
    source = _source_from_path(relative_set_path)
    set_name = _set_name_from_path(relative_set_path)
    capture = _capture_date_for_set(files, relative_set_path, members)
    classification = _classify_unsorted_files(source, files)
    altitude_summary = (
        _set_altitude_summary(files) if source.lower() not in {"i360", "insta360"} else {}
    )
    capture_context = _SpatialCaptureContext.from_classification(
        source=source,
        classification=classification,
        altitude_summary=altitude_summary,
    )
    embedded_points = _embedded_gps_points(files)
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        options.block_polygons,
        options.boundary_source,
        capture_context=capture_context,
    )
    split_candidate = _build_split_candidate(
        files,
        block_polygons=options.block_polygons,
        spatial_assignment=spatial_assignment,
        capture_context=capture_context,
    )
    capture_geometry = _build_capture_geometry(sidecar_points, embedded_points)
    candidate_block_id = _candidate_block_id_for_assignment(spatial_assignment)
    set_id = _set_id_for_path(source, capture["capture_date"], set_name, relative_set_path)
    sorting_candidate = _build_sorting_candidate(
        bucket,
        options.sorted_prefix,
        block_id=candidate_block_id,
        capture_date=capture["capture_date"],
        source=source,
        set_name=set_name,
        classification=classification,
        spatial_assignment=spatial_assignment,
    )
    set_prefix = "/".join(
        part for part in (unsorted_prefix, relative_set_path.strip("/")) if part
    )
    extracted_metadata = _build_extracted_metadata(
        files,
        capture=capture,
        source=source,
        set_name=set_name,
        spatial_assignment=spatial_assignment,
        split_candidate=split_candidate,
        capture_geometry=capture_geometry,
        set_id=set_id,
    )
    return {
        "set_id": set_id,
        "bucket": bucket,
        "set_prefix": set_prefix,
        "relative_set_path": relative_set_path,
        "object_count": len(members),
        "total_size": sum(member.size for member in members),
        "latest_modified": _latest_timestamp(members, lambda item: item.last_modified),
        "sample_keys": [member.key for member in members[: options.sample_limit]],
        "classification": classification,
        "extracted_metadata": extracted_metadata,
        "sorting_candidate": sorting_candidate,
        "files": files,
    }


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    block_polygons: _BlockPolygons | None,
    boundary_source: str | None,
    *,
    capture_context: _SpatialCaptureContext,
) -> dict[str, object] | None:
    """Assign parsed GPS points to a block when the caller supplied boundaries.

    Args:
        sidecar_points: Coordinates parsed from text sidecars.
        embedded_points: Coordinates recovered from source media.
        block_polygons: Optional field-boundary geometry.
        boundary_source: Optional provenance path for the boundary geometry.
        capture_context: Source and classification evidence for assignment policy.

    Returns:
        Spatial assignment evidence, or ``None`` when no boundaries are configured.
    """

    if block_polygons is None:
        return None
    return _assign_points_to_block(
        [*sidecar_points, *embedded_points],
        block_polygons,
        boundary_source=boundary_source,
        capture_context=capture_context,
    )


__all__ = ["build_set_record"]
