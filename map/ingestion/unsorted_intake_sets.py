"""Own grouping and metadata assembly for unsorted intake set planning.

``SetRecordOptions``, ``build_set_records``, and ``is_intake_object`` are public operations.
Grouping, metadata, GPS, spatial, and sorting helpers remain owned by focused modules.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.grouping_helpers import (
    group_items_by_key as _group_items_by_key,
    latest_timestamp as _latest_timestamp,
)
from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
)
from map.ingestion.extractor_outputs import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
    extractor_outputs_for_key as _extractor_outputs_for_key,
)
from map.ingestion.metadata_report_files import SidecarLoader as _SidecarLoader
from map.ingestion.s3_scanner import SortedMediaObject as _SortedMediaObject
from map.ingestion.spatial_assignment import (
    assign_points_to_block as _assign_points_to_block,
    candidate_block_id_for_assignment as _candidate_block_id_for_assignment,
)
from map.ingestion.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.spatial_geometry import build_capture_geometry as _build_capture_geometry
from map.ingestion.split_candidates import build_split_candidate as _build_split_candidate
from map.ingestion.s3_inventory import is_ignored_object_name as _is_ignored_object_name
from map.ingestion.gps_metadata_summary import (
    embedded_gps_points as _embedded_gps_points,
    sidecar_gps_points as _sidecar_gps_points,
    set_altitude_summary as _set_altitude_summary,
)
from map.ingestion.unsorted_embedded_gps import (
    add_embedded_gps_metadata as _add_embedded_gps_metadata,
    mark_embedded_gps_skipped_for_sidecars as _mark_embedded_gps_skipped_for_sidecars,
)
from map.ingestion.unsorted_i360_segments import (
    tag_i360_video_segment_groups as _tag_i360_video_segment_groups,
)
from map.ingestion.unsorted_intake_i360 import (
    annotate_i360_lrv_sidecars as _annotate_i360_lrv_sidecars,
)
from map.ingestion.unsorted_intake_metadata import (
    classification as _classify_unsorted_files,
    file_record as _file_record,
)
from map.ingestion.unsorted_intake_extracted_metadata import (
    build_extracted_metadata as _build_extracted_metadata,
)
from map.ingestion.unsorted_intake_paths import (
    capture_date_for_set as _capture_date_for_set,
    group_path as _group_path,
    set_id_for_path as _set_id_for_path,
    set_name_from_path as _set_name_from_path,
    source_from_path as _source_from_path,
)
from map.ingestion.unsorted_sorting_candidate import (
    build_sorting_candidate as _build_sorting_candidate,
)

__all__ = [
    "SetRecordOptions",
    "build_set_records",
    "is_intake_object",
]


@dataclass(frozen=True)
class SetRecordOptions:
    """Settings shared while building unsorted intake set records."""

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
    block_polygons: _BlockPolygons | None = None
    boundary_source: str | None = None


def build_set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[_SortedMediaObject],
    *,
    options: SetRecordOptions,
) -> list[dict[str, Any]]:
    """Build serialized report records for each grouped unsorted media set."""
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
        record = _set_record(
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
    return _tag_i360_video_segment_groups(records)


def _add_extractor_outputs(
    bucket: str,
    files: list[dict[str, Any]],
    *,
    config: _ExtractorOutputConfig,
    workers: int,
) -> None:
    """Attach external extractor results with bounded per-set parallelism."""

    candidates = [item for item in files if item.get("extraction_requirements")]
    if not candidates:
        return

    def _extract(item: Mapping[str, Any]) -> list[dict[str, Any]]:
        size = item.get("size")
        return _extractor_outputs_for_key(
            str(item["key"]),
            item.get("extraction_requirements") or [],
            config,
            bucket=bucket,
            size=int(size) if size is not None else None,
        )

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        outputs_by_file = list(executor.map(_extract, candidates))
    for item, outputs in zip(candidates, outputs_by_file, strict=True):
        if outputs:
            item["extractor_outputs"] = outputs


def _set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[_SortedMediaObject],
    *,
    options: SetRecordOptions,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Build one unsorted media set record with metadata and sorting hints."""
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
        _add_extractor_outputs(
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


def _group_objects(
    objects: Iterable[_SortedMediaObject],
) -> list[tuple[str, list[_SortedMediaObject]]]:
    """Group unsorted objects into logical capture sets keyed by relative path."""
    return _group_items_by_key(objects, lambda item: _group_path(item.relative_path))


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    block_polygons: _BlockPolygons | None,
    boundary_source: str | None,
    *,
    capture_context: _SpatialCaptureContext,
) -> dict[str, object] | None:
    """Assign parsed GPS sidecar points to blocks when boundaries are available."""

    if block_polygons is None:
        return None
    return _assign_points_to_block(
        [*sidecar_points, *embedded_points],
        block_polygons,
        boundary_source=boundary_source,
        capture_context=capture_context,
    )


def is_intake_object(payload: Mapping[str, Any]) -> bool:
    """Ignore empty keys and placeholder objects in the unsorted prefix."""
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    return not _is_ignored_object_name(Path(key).name)
