"""Row assembly helpers for unsorted-media operator review tables."""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from map.ingestion.review_table_gps import build_review_gps_cells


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
    "capture_geometry",
    "destination_uri",
]


def build_review_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return sorted compact review-table rows from an unsorted intake report."""

    review_by_set = {
        str(item.get("set_id") or ""): item for item in report.get("review_queue", [])
    }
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

    set_id = str(item.get("set_id") or "")
    review = dict(review_by_set.get(set_id) or {})
    classification = dict(item.get("classification") or {})
    candidate = dict(item.get("sorting_candidate") or {})
    metadata = dict(item.get("extracted_metadata") or {})
    spatial = dict(metadata.get("spatial_assignment") or {})
    sidecar = dict(metadata.get("sidecar_gps_summary") or {})
    embedded = dict(metadata.get("embedded_gps_summary") or {})
    capture_geometry = dict(metadata.get("capture_geometry") or {})
    reasons = review.get("reasons") or candidate.get("reasons") or []
    categories = review.get("categories") or []
    return {
        "priority": str(review.get("priority") or "ready"),
        "set_id": set_id,
        "relative_set_path": str(item.get("relative_set_path") or ""),
        "asset_class": str(classification.get("asset_class") or "unknown"),
        "sorting_status": str(candidate.get("status") or "unknown"),
        "review_categories": ", ".join(str(value) for value in categories),
        "reasons": "; ".join(str(value) for value in reasons),
        "block_id": str(candidate.get("block_id") or spatial.get("block_id") or ""),
        "suggested_block_id": str(spatial.get("suggested_block_id") or ""),
        "assignment_confidence": str(spatial.get("assignment_confidence") or ""),
        "block_counts": _json_cell(spatial.get("block_counts") or {}),
        **build_review_gps_cells(sidecar, embedded),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
    }


def _sort_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
    """Return the stable sort key for review-table rows."""

    priority_rank = {"high": 0, "normal": 1, "ready": 2}
    return (
        priority_rank.get(str(item.get("priority") or ""), 3),
        str(item.get("sorting_status") or ""),
        str(item.get("relative_set_path") or ""),
    )


def _json_cell(value: Any) -> str:
    """Return deterministic compact JSON for a CSV cell value."""

    if not value:
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


__all__ = [
    "REVIEW_TABLE_COLUMNS",
    "build_review_rows",
    "summarize_review_rows",
]
