"""Post-process intake reports with GIS boundary spatial classification."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.boundaries import DEFAULT_BOUNDARY_SOURCE
from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.spatial_assignment import (
    assign_points_to_block,
)
from map.ingestion.spatial_geometry import build_spatial_record_candidates
from map.ingestion.spatial_kml import BlockPolygons, Coordinate, parse_kml_polygons
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX
from map.ingestion.unsorted_intake_sets import build_sorting_candidate
from scripts.json_helpers import write_json


def classify_unsorted_report_spatially(
    report: Mapping[str, Any],
    block_polygons: BlockPolygons,
    *,
    boundary_source: str | None = None,
    sorted_prefix: str = DEFAULT_SORTED_PREFIX,
) -> dict[str, Any]:
    """Assign blocks and route IDs to an unsorted intake report from capture geometry."""

    bucket = str(dict(report.get("source") or {}).get("bucket") or "")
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
    points = _points_from_capture_geometry(capture_geometry)
    if not points:
        return media_set, {"status": "skipped", "reason": "missing_capture_geometry"}

    assignment = assign_points_to_block(
        points,
        block_polygons,
        boundary_source=boundary_source,
    )
    route_id = _route_id(media_set, capture_geometry)
    if route_id is not None:
        assignment["route_id"] = route_id
    metadata["spatial_assignment"] = assignment
    metadata["spatial_record_candidates"] = build_spatial_record_candidates(
        str(media_set.get("set_id") or "unknown-set"),
        capture_geometry,
        assignment,
    )
    media_set["extracted_metadata"] = metadata
    media_set["sorting_candidate"] = build_sorting_candidate(
        bucket,
        sorted_prefix,
        block_id=_candidate_block_id(assignment),
        capture_date=_optional_str(metadata.get("capture_date")),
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


def _points_from_capture_geometry(value: Any) -> list[Coordinate]:
    if not isinstance(value, Mapping):
        return []
    path = value.get("capture_path")
    if isinstance(path, Mapping):
        return _coordinates(path.get("coordinates"))
    point = value.get("point")
    if isinstance(point, Mapping):
        return _coordinates([point.get("coordinates")])
    return []


def _coordinates(value: Any) -> list[Coordinate]:
    points: list[Coordinate] = []
    if not isinstance(value, Sequence) or isinstance(value, str):
        return points
    for item in value:
        if not isinstance(item, Sequence) or isinstance(item, str) or len(item) < 2:
            continue
        lon, lat = item[:2]
        points.append((float(lon), float(lat)))
    return points


def _route_id(item: Mapping[str, Any], capture_geometry: Any) -> str | None:
    if not isinstance(capture_geometry, Mapping) or not isinstance(
        capture_geometry.get("capture_path"),
        Mapping,
    ):
        return None
    set_id = str(item.get("set_id") or "unknown-set")
    return f"{set_id}-capture-path"


def _candidate_block_id(spatial_assignment: Mapping[str, Any]) -> str | None:
    if spatial_assignment.get("assignment_confidence") not in {"high", "medium"}:
        return None
    block_id = spatial_assignment.get("block_id")
    return str(block_id) if block_id else None


def _optional_str(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None
