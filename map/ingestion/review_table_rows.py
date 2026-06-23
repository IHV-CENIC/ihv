"""Row assembly helpers for unsorted-media operator review tables."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.report_sets import report_relative_set_path, report_set_id
from map.ingestion.review_table_cells import compact_json_cell
from map.ingestion.review_table_gps import build_review_gps_cells
from map.ingestion.sorting_candidates import (
    sorting_candidate,
    sorting_candidate_reasons,
    sorting_candidate_status,
)


REVIEW_TABLE_COLUMNS = [
    "priority",
    "set_id",
    "relative_set_path",
    "asset_class",
    "sorting_status",
    "review_categories",
    "reasons",
    "block_id",
    "suggested_block_id",
    "assignment_confidence",
    "block_counts",
    "gps_point_count",
    "gps_source",
    "first_gps_lon",
    "first_gps_lat",
    "last_gps_lon",
    "last_gps_lat",
    "gps_sample_points",
    "average_altitude_m",
    "capture_geometry",
    "destination_uri",
]


def build_review_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return sorted compact review-table rows from an unsorted intake report."""

    review_by_set = {report_set_id(item): item for item in report.get("review_queue", [])}
    rows = [_review_row(item, review_by_set) for item in report.get("sets", [])]
    rows.sort(key=_sort_key)
    return rows


def summarize_review_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Return row-count summary values for review-table artifacts."""

    return {
        "row_count": len(rows),
        "review_row_count": sum(1 for item in rows if item["sorting_status"] != "ready"),
        "ready_row_count": sum(1 for item in rows if item["sorting_status"] == "ready"),
    }


def _review_row(
    item: Mapping[str, Any],
    review_by_set: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Return one flattened review-table row for an intake set."""

    set_id = report_set_id(item)
    review = dict(review_by_set.get(set_id) or {})
    classification = dict(item.get("classification") or {})
    candidate = sorting_candidate(item)
    metadata = dict(item.get("extracted_metadata") or {})
    spatial = dict(metadata.get("spatial_assignment") or {})
    sidecar = dict(metadata.get("sidecar_gps_summary") or {})
    embedded = dict(metadata.get("embedded_gps_summary") or {})
    altitude = dict(metadata.get("altitude_summary") or {})
    capture_geometry = dict(metadata.get("capture_geometry") or {})
    reasons = review.get("reasons") or sorting_candidate_reasons(item)
    categories = review.get("categories") or []
    return {
        "priority": str(review.get("priority") or "ready"),
        "set_id": set_id,
        "relative_set_path": report_relative_set_path(item),
        "asset_class": str(classification.get("asset_class") or "unknown"),
        "sorting_status": sorting_candidate_status(item) or "unknown",
        "review_categories": ", ".join(str(value) for value in categories),
        "reasons": "; ".join(str(value) for value in reasons),
        "block_id": str(candidate.get("block_id") or spatial.get("block_id") or ""),
        "suggested_block_id": str(spatial.get("suggested_block_id") or ""),
        "assignment_confidence": str(spatial.get("assignment_confidence") or ""),
        "block_counts": compact_json_cell(spatial.get("block_counts") or {}),
        **build_review_gps_cells(sidecar, embedded),
        "average_altitude_m": _average_altitude_cell(altitude),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
    }


def _average_altitude_cell(altitude: Mapping[str, Any]) -> str:
    """Return a compact average altitude cell in meters."""

    value = altitude.get("average_altitude_m")
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return ""


def _sort_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
    """Return the stable sort key for review-table rows."""

    priority_rank = {"high": 0, "normal": 1, "ready": 2}
    return (
        priority_rank.get(str(item.get("priority") or ""), 3),
        str(item.get("sorting_status") or ""),
        report_relative_set_path(item),
    )


__all__ = [
    "REVIEW_TABLE_COLUMNS",
    "build_review_rows",
    "summarize_review_rows",
]
