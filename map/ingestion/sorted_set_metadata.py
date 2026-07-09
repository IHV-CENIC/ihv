"""Set-level metadata extraction for sorted-media reports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
from map.ingestion.extractor_outputs import (
    extractor_output_summary,
    required_extractor_packages,
    required_tools,
)
from map.ingestion.gps_metadata_summary import (
    embedded_gps_points,
    embedded_gps_summary,
    sidecar_gps_points,
    sidecar_gps_summary,
    set_altitude_summary,
)
from map.ingestion.grouping_helpers import group_items_by_key
from map.ingestion.sorted_embedded_gps import (
    add_sorted_embedded_gps_metadata,
    mark_sorted_embedded_gps_skipped_for_sidecars,
)
from map.ingestion.sorted_paths import parse_sorted_set_path
from map.ingestion.spatial_assignment import assign_points_to_block
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
)
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.split_candidates import build_split_candidate
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake_metadata import classification as classify_files


@dataclass(frozen=True)
class SortedSetMetadataOptions:
    """Settings shared while enriching sorted set records with intake evidence."""

    endpoint_url: str | None
    block_polygons: BlockPolygons | None
    boundary_source: str | None
    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_sample_every: int
    skip_embedded_gps_when_sidecar_points: bool
    embedded_gps_cache_root: str | None
    embedded_gps_loader: EmbeddedGpsLoader
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None


def build_sorted_set_metadata_by_parent(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    options: SortedSetMetadataOptions,
) -> dict[str, dict[str, Any]]:
    """Build unsorted-intake-style evidence for each existing sorted set.

    Args:
        bucket: S3 bucket that owns the sorted media objects.
        files: Sorted file records grouped into set parents by ``relative_parent``.
        options: GPS extraction, cache, and spatial assignment settings.

    Returns:
        Mapping from sorted set parent path to extracted metadata evidence.
    """

    extracted_by_parent: dict[str, dict[str, Any]] = {}
    embedded_sets_used = 0
    for relative_parent, members in group_items_by_key(
        files, lambda item: str(item["relative_parent"])
    ):
        has_sidecar_points = bool(sidecar_gps_points(members))
        embedded_allowed = options.parse_embedded_gps_content and (
            options.max_embedded_gps_sets <= 0
            or embedded_sets_used < options.max_embedded_gps_sets
        )
        if (
            embedded_allowed
            and options.skip_embedded_gps_when_sidecar_points
            and has_sidecar_points
        ):
            mark_sorted_embedded_gps_skipped_for_sidecars(
                members,
                sample_every=options.embedded_gps_sample_every,
            )
            embedded_allowed = False
        if embedded_allowed:
            attempted = add_sorted_embedded_gps_metadata(
                bucket,
                members,
                endpoint_url=options.endpoint_url,
                max_points=options.embedded_gps_max_points,
                max_files=options.max_embedded_gps_files_per_set,
                max_media_bytes=options.max_embedded_gps_media_bytes,
                sample_every=options.embedded_gps_sample_every,
                cache_root=options.embedded_gps_cache_root,
                embedded_gps_loader=options.embedded_gps_loader,
                embedded_gps_batch_loader=options.embedded_gps_batch_loader,
            )
            if attempted > 0:
                embedded_sets_used += 1
        extracted_by_parent[relative_parent] = _sorted_set_extracted_metadata(
            relative_parent,
            members,
            block_polygons=options.block_polygons,
            boundary_source=options.boundary_source,
        )
    return extracted_by_parent


def _sorted_set_extracted_metadata(
    relative_parent: str,
    files: Sequence[Mapping[str, Any]],
    *,
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
) -> dict[str, Any]:
    """Build sorted-set evidence using the same primitives as unsorted intake."""

    path_parts = parse_sorted_set_path(relative_parent)
    sidecar_points = sidecar_gps_points(files)
    embedded_points = embedded_gps_points(files)
    classification = classify_files(str(path_parts.source or ""), files)
    altitude = (
        set_altitude_summary(files)
        if str(path_parts.source or "").lower() not in {"i360", "insta360"}
        else {}
    )
    capture_context = SpatialCaptureContext.from_classification(
        source=path_parts.source,
        classification=classification,
        altitude_summary=altitude,
    )
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        block_polygons,
        boundary_source,
        capture_context=capture_context,
    )
    split_candidate = build_split_candidate(
        files,
        block_polygons=block_polygons,
        spatial_assignment=spatial_assignment,
        capture_context=capture_context,
    )
    capture_geometry = build_capture_geometry(sidecar_points, embedded_points)
    sidecar_summary = sidecar_gps_summary(files)
    embedded_summary = embedded_gps_summary(files)
    metadata: dict[str, Any] = {
        "capture_date": path_parts.capture_date,
        "capture_date_source": "sorted_path" if path_parts.capture_date else None,
        "source": path_parts.source,
        "set_name": path_parts.set_name,
        "extensions": sorted({str(item["extension"]) for item in files}),
        "media_kind_counts": sorted_string_counts(item["media_kind"] for item in files),
        "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
        "required_tools": required_tools(files),
        "required_extractor_packages": required_extractor_packages(files),
        "extractor_outputs_summary": extractor_output_summary(files),
        "sidecar_gps_summary": sidecar_summary,
        "embedded_gps_summary": embedded_summary,
        "filename_datetime_tokens": sorted(
            {
                str(item["filename_metadata"]["date_token"])
                for item in files
                if item["filename_metadata"].get("date_token")
            }
        ),
        "multispectral_bands": sorted(
            {
                str(item["filename_metadata"]["multispectral_band"])
                for item in files
                if item["filename_metadata"].get("multispectral_band")
            }
        ),
        "classification": classification,
    }
    if altitude:
        metadata["altitude_summary"] = altitude
    if spatial_assignment is not None:
        metadata["spatial_assignment"] = spatial_assignment
    if split_candidate is not None:
        metadata["split_candidate"] = split_candidate
    if capture_geometry is not None:
        set_id = "-".join(
            part
            for part in (
                path_parts.block_id,
                path_parts.capture_date,
                path_parts.source,
                path_parts.set_name,
            )
            if part
        )
        metadata["capture_geometry"] = capture_geometry
        metadata["spatial_record_candidates"] = build_spatial_record_candidates(
            set_id or relative_parent.replace("/", "-") or "sorted-media-set",
            capture_geometry,
            spatial_assignment,
        )
    metadata["coordinate_summary"] = _coordinate_summary(
        files,
        capture_geometry,
        spatial_assignment,
        sidecar_summary=sidecar_summary,
        embedded_summary=embedded_summary,
        altitude_summary=altitude,
    )
    return metadata


def _coordinate_summary(
    files: Sequence[Mapping[str, Any]],
    capture_geometry: Mapping[str, Any] | None,
    spatial_assignment: Mapping[str, Any] | None,
    *,
    sidecar_summary: Mapping[str, Any],
    embedded_summary: Mapping[str, Any],
    altitude_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build set-level coordinate details from sidecar and embedded evidence."""

    evidence_files = _gps_evidence_files(files)
    summary: dict[str, Any] = {
        "point_count": int((capture_geometry or {}).get("point_count") or 0),
        "source_point_counts": {
            "embedded_gps": int(embedded_summary.get("point_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("point_count") or 0),
        },
        "source_file_counts": {
            "embedded_gps": int(embedded_summary.get("media_file_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("sidecar_file_count") or 0),
        },
        "files_with_gps_count": sum(
            1 for item in evidence_files if int(item.get("point_count") or 0) > 0
        ),
        "evidence_files": evidence_files,
    }
    if altitude_summary:
        summary["altitude_summary"] = dict(altitude_summary)
    if capture_geometry:
        for key in ("bbox", "geometry_source", "sources"):
            if key in capture_geometry:
                summary[key] = capture_geometry[key]
        if isinstance(capture_geometry.get("capture_path"), Mapping):
            summary["geometry_type"] = "line"
        elif isinstance(capture_geometry.get("point"), Mapping):
            summary["geometry_type"] = "point"
    if spatial_assignment:
        for key in (
            "assignment_confidence",
            "assignment_method",
            "block_counts",
            "block_id",
            "ignored_block_counts",
            "ignored_block_outlier_threshold_ratio",
            "nearest_block",
            "nearest_block_distance_m",
            "suggested_block_id",
            "unmatched_point_count",
        ):
            if key in spatial_assignment:
                summary[key] = spatial_assignment[key]
    return summary


def _gps_evidence_files(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return per-file coordinate evidence details for one sorted set."""

    evidence: list[dict[str, Any]] = []
    for item in files:
        for metadata_key, source in (
            ("sidecar_gps_metadata", "sidecar_gps"),
            ("embedded_gps_metadata", "embedded_gps"),
        ):
            metadata = item.get(metadata_key)
            if not isinstance(metadata, Mapping):
                continue
            evidence.append(
                {
                    "extension": item.get("extension"),
                    "file_name": item.get("file_name"),
                    "first_point": metadata.get("first_point"),
                    "last_point": metadata.get("last_point"),
                    "media_kind": item.get("media_kind"),
                    "point_count": int(metadata.get("point_count") or 0),
                    "relative_path": item.get("relative_path"),
                    "source": source,
                }
            )
    return evidence


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
    *,
    capture_context: SpatialCaptureContext,
) -> dict[str, object] | None:
    """Assign sorted-set GPS evidence to blocks when boundaries are configured."""

    if block_polygons is None:
        return None
    return assign_points_to_block(
        [*sidecar_points, *embedded_points],
        block_polygons,
        boundary_source=boundary_source,
        capture_context=capture_context,
    )
