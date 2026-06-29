"""Post-process intake reports with GIS boundary spatial classification."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.boundaries import DEFAULT_BOUNDARY_SOURCE
from map.ingestion.report_sets import report_source_bucket
from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.spatial_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_geometry import (
    build_spatial_record_candidates,
    capture_path_route_id,
    points_from_capture_geometry,
)
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX
from map.ingestion.unsorted_sorting_candidate import build_sorting_candidate
from map.ingestion.value_helpers import optional_stripped_text
from scripts.json_helpers import write_json


def classify_unsorted_report_spatially(
    report: Mapping[str, Any],
    block_polygons: BlockPolygons,
    *,
    boundary_source: str | None = None,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> dict[str, Any]:
    """Assign blocks and route IDs to an unsorted intake report from capture geometry.

    Args:
        report: Unsorted intake report containing source metadata and set entries.
        block_polygons: Parsed vineyard block polygons used for point-in-polygon matching.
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
            block_polygons=block_polygons,
            boundary_source=boundary_source,
            sorted_prefix=sorted_prefix,
        )
        sets.append(classified)
        events.append(event)

    review_queue = build_unsorted_review_queue(sets)
    updated = copy.deepcopy(dict(report))
    summary = dict(updated.get("summary") or {})
    summary["by_sorting_status"] = sorted_string_counts(
        item["sorting_candidate"]["status"] for item in sets
    )
    summary["review_queue"] = review_queue_summary(review_queue)
    summary["spatial_classification"] = _classification_summary(events, boundary_source)
    updated["summary"] = summary
    updated["review_queue"] = review_queue
    updated["sets"] = sets
    return updated


def build_spatial_classification_report(
    report_path: str | Path,
    *,
    boundary_source: str | Path = DEFAULT_BOUNDARY_SOURCE,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> dict[str, Any]:
    """Load an intake report and classify capture geometry against GIS boundaries."""

    source = Path(boundary_source)
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return classify_unsorted_report_spatially(
        report,
        parse_kml_polygons(source),
        boundary_source=str(source),
        sorted_prefix=sorted_prefix,
    )


def write_spatial_classification_report(
    report_path: str | Path,
    output_path: str | Path,
    *,
    boundary_source: str | Path = DEFAULT_BOUNDARY_SOURCE,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> Path:
    """Write a spatially classified copy of an unsorted intake report."""

    output = Path(output_path)
    classified = build_spatial_classification_report(
        report_path,
        boundary_source=boundary_source,
        sorted_prefix=sorted_prefix,
    )
    write_json(output, classified, create_parents=True, sort_keys=True)
    return output


def _classify_set(
    item: Mapping[str, Any],
    *,
    bucket: str,
    block_polygons: BlockPolygons,
    boundary_source: str | None,
    sorted_prefix: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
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
    )
    assignment = assign_points_to_block(
        points,
        block_polygons,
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
