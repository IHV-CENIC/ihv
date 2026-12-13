"""Post-process intake reports with GIS boundary spatial classification."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.review.report_update_helpers import updated_review_queue_report_payload
from ingestion.contracts.report_sets import report_source_bucket
from ingestion.spatial.spatial_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from ingestion.spatial.spatial_capture_context import SpatialCaptureContext
from ingestion.spatial.spatial_capture_geometry import points_from_capture_geometry
from ingestion.catalog.live.spatial_boundary_source import load_spatial_boundary_snapshot
from ingestion.spatial.spatial_record_candidates import (
    build_spatial_record_candidates,
    capture_path_route_id,
)
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons
from common.values.summary_values import sorted_string_counts
from ingestion.intake.unsorted_intake_options import DEFAULT_SORTED_PREFIX
from ingestion.intake.unsorted_sorting_candidate import build_sorting_candidate
from common.values.text_values import optional_stripped_text
from common.io.json_helpers import load_json_object


def classify_unsorted_report_spatially(
    report: Mapping[str, Any],
    boundaries: SpatialBoundaryPolygons,
    *,
    boundary_source: str | None = None,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> dict[str, Any]:
    """Assign blocks and route IDs to an unsorted intake report from capture geometry.

    Args:
        report: Unsorted intake report containing source metadata and set entries.
        boundaries: Parsed physical-block and UgCS route polygons.
        boundary_source: Optional source label recorded in spatial-classification events.
        sorted_prefix: Destination prefix root used when rebuilding sorting candidates.

    Returns:
        Deep-copied report with classified sets, refreshed review queue data, and
        spatial-classification summary counts.
    """

    bucket = report_source_bucket(report)
    sets: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        classified, event = _classify_set(
            item,
            bucket=bucket,
            boundaries=boundaries,
            boundary_source=boundary_source,
            sorted_prefix=sorted_prefix,
        )
        sets.append(classified)
        events.append(event)

    return updated_review_queue_report_payload(
        report,
        sets=sets,
        summary_updates={
            "spatial_classification": _classification_summary(events, boundary_source)
        },
    )


def build_spatial_classification_report(
    report_path: str | Path,
    *,
    boundary_source: str,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> dict[str, Any]:
    """Load an intake report and classify capture geometry against GIS boundaries.

    Args:
        report_path: Object-shaped intake report to classify.
        boundary_source: Canonical PostGIS URI used for point assignment.
        sorted_prefix: Destination prefix used for ready sorting candidates.

    Returns:
        Classified report with spatial evidence and updated sorting candidates.

    Raises:
        ValueError: If the report JSON is not an object.
    """

    report = load_json_object(Path(report_path))
    snapshot = load_spatial_boundary_snapshot(boundary_source)
    if snapshot is None:
        raise ValueError(f"Boundary source returned no polygons: {boundary_source}")
    return classify_unsorted_report_spatially(
        report,
        snapshot.polygons,
        boundary_source=snapshot.source,
        sorted_prefix=sorted_prefix,
    )


def _classify_set(
    item: Mapping[str, Any],
    *,
    bucket: str,
    boundaries: SpatialBoundaryPolygons,
    boundary_source: str | None,
    sorted_prefix: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Classify one media set against the loaded boundaries.

    The set record is copied first, so classification never edits the caller's record.

    Args:
        item: One media set record.
        bucket: Source bucket name.
        boundaries: Loaded block and route boundary polygons.
        boundary_source: URI the boundaries came from, when one is known.
        sorted_prefix: Prefix the sorted tree lives under.

    Returns:
        The classified set record and its classification event.
    """

    media_set = copy.deepcopy(dict(item))
    metadata = dict(media_set.get("extracted_metadata") or {})
    capture_geometry = metadata.get("capture_geometry")
    points = points_from_capture_geometry(capture_geometry)
    if not points:
        return media_set, {"status": "skipped", "reason": "missing_capture_geometry"}

    classification = dict(media_set.get("classification") or {})
    sorting_candidate = dict(media_set.get("sorting_candidate") or {})
    source = optional_stripped_text(metadata.get("source")) or optional_stripped_text(
        sorting_candidate.get("source")
    )
    capture_context = SpatialCaptureContext.from_classification(
        source=source,
        classification=classification,
        altitude_summary=metadata.get("altitude_summary")
        if isinstance(metadata.get("altitude_summary"), dict)
        else None,
    )
    assignment = assign_points_to_block(
        points,
        boundaries,
        boundary_source=boundary_source,
        capture_context=capture_context,
    )
    set_id = str(media_set.get("set_id") or "unknown-set")
    route_id = capture_path_route_id(set_id, capture_geometry)
    if route_id is not None:
        assignment["route_id"] = route_id
    metadata["spatial_assignment"] = assignment
    metadata["spatial_record_candidates"] = build_spatial_record_candidates(
        set_id,
        capture_geometry,
        assignment,
    )
    media_set["extracted_metadata"] = metadata
    media_set["sorting_candidate"] = build_sorting_candidate(
        bucket,
        sorted_prefix,
        block_id=candidate_block_id_for_assignment(assignment),
        capture_date=optional_stripped_text(metadata.get("capture_date")),
        source=str(metadata.get("source") or "unknown"),
        set_name=str(metadata.get("set_name") or "unknown"),
        classification=dict(media_set.get("classification") or {}),
        spatial_assignment=assignment,
    )
    return media_set, {
        "assignment_confidence": assignment.get("assignment_confidence"),
        "assignment_method": assignment.get("assignment_method"),
        "route_id": route_id,
        "status": "classified",
    }


def _classification_summary(
    events: Sequence[Mapping[str, Any]],
    boundary_source: str | None,
) -> dict[str, Any]:
    """Total one classification run into its report summary."""

    classified = [event for event in events if event.get("status") == "classified"]
    skipped = [event for event in events if event.get("status") == "skipped"]
    return {
        "boundary_source": boundary_source,
        "classified_set_count": len(classified),
        "missing_capture_geometry_count": sum(
            1 for event in skipped if event.get("reason") == "missing_capture_geometry"
        ),
        "route_count": sum(1 for event in classified if event.get("route_id")),
        "set_count": len(events),
        "by_assignment_confidence": sorted_string_counts(
            str(event.get("assignment_confidence") or "") for event in classified
        ),
        "by_assignment_method": sorted_string_counts(
            str(event.get("assignment_method") or "") for event in classified
        ),
    }
