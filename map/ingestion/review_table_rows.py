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
    "review_row_id",
    "set_id",
    "source_set_id",
    "relative_set_path",
    "source",
    "type",
    "first_timestamp",
    "last_timestamp",
    "asset_class",
    "sorting_status",
    "review_categories",
    "reasons",
    "block_id",
    "suggested_block_id",
    "best_fit_block_id",
    "best_fit_kind",
    "best_fit_confidence",
    "best_fit_coverage",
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
    "split_action",
    "split_block_id",
    "split_blocks",
    "split_section_index",
    "split_section_count",
    "split_start_file",
    "split_start_timestamp",
    "split_end_file",
    "split_end_timestamp",
    "split_media_file_count",
    "split_primary_media_file_count",
    "split_shared_context_blocks",
    "split_shared_context_media_file_count",
    "split_shared_context_point_count",
    "split_duplicated_sidecar_file_count",
    "split_route_boundary_blocks",
    "split_route_boundary_point_count",
]


def build_review_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return sorted compact review-table rows from an unsorted intake report."""

    review_by_set = {report_set_id(item): item for item in report.get("review_queue", [])}
    rows = []
    for item in report.get("sets", []):
        base_row = _review_row(item, review_by_set)
        rows.extend(_split_rows(base_row, item) or [base_row])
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
    best_fit = dict(spatial.get("best_fit") or {})
    sidecar = dict(metadata.get("sidecar_gps_summary") or {})
    embedded = dict(metadata.get("embedded_gps_summary") or {})
    altitude = dict(metadata.get("altitude_summary") or {})
    capture_geometry = dict(metadata.get("capture_geometry") or {})
    first_timestamp, last_timestamp = _set_timestamp_cells(item, metadata)
    reasons = review.get("reasons") or sorting_candidate_reasons(item)
    categories = review.get("categories") or []
    return {
        "priority": str(review.get("priority") or "ready"),
        "review_row_id": set_id,
        "set_id": set_id,
        "source_set_id": set_id,
        "relative_set_path": report_relative_set_path(item),
        "source": _source_cell(item, metadata),
        "type": _type_cell(classification, metadata),
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "asset_class": str(classification.get("asset_class") or "unknown"),
        "sorting_status": sorting_candidate_status(item) or "unknown",
        "review_categories": ", ".join(str(value) for value in categories),
        "reasons": "; ".join(str(value) for value in reasons),
        "block_id": str(candidate.get("block_id") or spatial.get("block_id") or ""),
        "suggested_block_id": str(spatial.get("suggested_block_id") or ""),
        "best_fit_block_id": str(best_fit.get("block_id") or ""),
        "best_fit_kind": str(best_fit.get("boundary_kind") or ""),
        "best_fit_confidence": str(best_fit.get("confidence") or ""),
        "best_fit_coverage": _best_fit_coverage_cell(best_fit),
        "assignment_confidence": str(spatial.get("assignment_confidence") or ""),
        "block_counts": compact_json_cell(spatial.get("block_counts") or {}),
        **build_review_gps_cells(sidecar, embedded),
        "average_altitude_m": _average_altitude_cell(altitude),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
        **_empty_split_cells(),
    }


def _split_rows(
    base_row: Mapping[str, Any],
    item: Mapping[str, Any],
) -> list[dict[str, Any]]:
    metadata = dict(item.get("extracted_metadata") or {})
    split_candidate = metadata.get("split_candidate")
    if not isinstance(split_candidate, Mapping) or not split_candidate.get("candidate"):
        return []
    sections = [
        section
        for section in split_candidate.get("sections") or []
        if isinstance(section, Mapping)
    ]
    if len(sections) < 2:
        return []

    rows: list[dict[str, Any]] = []
    blocks = ", ".join(str(block) for block in split_candidate.get("blocks") or [])
    message = str(split_candidate.get("message") or "").strip()
    base_reasons = str(base_row.get("reasons") or "")
    route_boundary_blocks = compact_json_cell(
        split_candidate.get("route_boundary_block_counts") or {}
    )
    shared_context = (
        split_candidate.get("shared_context")
        if isinstance(split_candidate.get("shared_context"), Mapping)
        else {}
    )
    for index, section in enumerate(sections, start=1):
        block_id = str(section.get("block_id") or "")
        row = dict(base_row)
        row.update(
            {
                "review_row_id": f"{base_row.get('set_id')}::split::{block_id}",
                "priority": "high",
                "sorting_status": "needs_split",
                "review_categories": _append_category(
                    str(base_row.get("review_categories") or ""),
                    "split_candidate",
                ),
                "reasons": "; ".join(
                    item
                    for item in (base_reasons, message)
                    if item
                ),
                "block_id": block_id,
                "suggested_block_id": block_id,
                "destination_uri": _split_destination_uri(row, item, block_id),
                "split_action": str(split_candidate.get("action") or "split_block"),
                "split_block_id": block_id,
                "split_blocks": blocks,
                "split_section_index": index,
                "split_section_count": int(split_candidate.get("section_count") or 0),
                "split_start_file": str(section.get("start_file") or ""),
                "split_start_timestamp": str(section.get("start_timestamp") or ""),
                "split_end_file": str(section.get("end_file") or ""),
                "split_end_timestamp": str(section.get("end_timestamp") or ""),
                "split_media_file_count": int(section.get("media_file_count") or 0),
                "split_primary_media_file_count": int(
                    section.get("primary_media_file_count") or 0
                ),
                "split_shared_context_blocks": compact_json_cell(
                    shared_context.get("block_counts") or {}
                ),
                "split_shared_context_media_file_count": int(
                    shared_context.get("media_file_count") or 0
                ),
                "split_shared_context_point_count": int(
                    shared_context.get("point_count") or 0
                ),
                "split_duplicated_sidecar_file_count": int(
                    split_candidate.get("duplicated_sidecar_file_count") or 0
                ),
                "split_route_boundary_blocks": route_boundary_blocks,
                "split_route_boundary_point_count": int(
                    split_candidate.get("route_boundary_point_count") or 0
                ),
            }
        )
        rows.append(row)
    return rows


def _empty_split_cells() -> dict[str, Any]:
    return {
        "split_action": "",
        "split_block_id": "",
        "split_blocks": "",
        "split_section_index": "",
        "split_section_count": "",
        "split_start_file": "",
        "split_start_timestamp": "",
        "split_end_file": "",
        "split_end_timestamp": "",
        "split_media_file_count": "",
        "split_primary_media_file_count": "",
        "split_shared_context_blocks": "",
        "split_shared_context_media_file_count": "",
        "split_shared_context_point_count": "",
        "split_duplicated_sidecar_file_count": "",
        "split_route_boundary_blocks": "",
        "split_route_boundary_point_count": "",
    }


def _append_category(existing: str, category: str) -> str:
    values = [value.strip() for value in existing.split(",") if value.strip()]
    if category not in values:
        values.append(category)
    return ", ".join(values)


def _split_destination_uri(
    row: Mapping[str, Any],
    item: Mapping[str, Any],
    block_id: str,
) -> str:
    candidate = dict(item.get("sorting_candidate") or {})
    destination = str(row.get("destination_uri") or candidate.get("destination_uri") or "")
    if "/BLOCKS/_review/" in destination:
        return destination.replace("/BLOCKS/_review/", f"/BLOCKS/{block_id}/", 1)
    return destination


def _source_cell(item: Mapping[str, Any], metadata: Mapping[str, Any]) -> str:
    """Return the normalized source label for a set."""

    source = str(metadata.get("source") or "").strip()
    if source:
        return source
    relative_path = report_relative_set_path(item).strip("/")
    return relative_path.split("/", 1)[0].lower() if relative_path else ""


def _best_fit_coverage_cell(best_fit: Mapping[str, Any]) -> str:
    value = best_fit.get("coverage_percent")
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.1f}%"
    except (TypeError, ValueError):
        return str(value)


def _type_cell(
    classification: Mapping[str, Any],
    metadata: Mapping[str, Any],
) -> str:
    """Return the operator-facing media type label for a set."""

    asset_class = str(classification.get("asset_class") or "")
    media_kind_counts = dict(metadata.get("media_kind_counts") or {})
    has_video = int(media_kind_counts.get("video") or 0) > 0
    has_image = any(int(media_kind_counts.get(kind) or 0) > 0 for kind in ("image", "raster"))
    if asset_class == "i360_row_video":
        return "360"
    if asset_class == "drone_multispectral":
        return "multispectral imgs"
    if has_video and has_image:
        return "mixed"
    if asset_class == "drone_rgb_video" or has_video:
        return "video"
    if asset_class == "drone_rgb_image" or has_image:
        return "rgb imgs"
    return "mixed"


def _set_timestamp_cells(
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
) -> tuple[str, str]:
    """Return first and last capture timestamps for primary media in a set."""

    timestamps = sorted(
        timestamp
        for file_record in item.get("files") or []
        if isinstance(file_record, Mapping) and _is_primary_media_file(file_record)
        for timestamp in [_filename_timestamp(file_record.get("filename_metadata"))]
        if timestamp
    )
    if timestamps:
        return timestamps[0], timestamps[-1]
    capture_date = str(metadata.get("capture_date") or "")
    return capture_date, capture_date


def _is_primary_media_file(file_record: Mapping[str, Any]) -> bool:
    """Return whether a file should contribute capture timestamps."""

    if str(file_record.get("role") or "") == "sidecar":
        return False
    return str(file_record.get("media_kind") or "") in {"image", "raster", "video"}


def _filename_timestamp(metadata: Any) -> str:
    """Return an ISO-like timestamp from filename metadata tokens."""

    if not isinstance(metadata, Mapping):
        return ""
    date_token = str(metadata.get("date_token") or "")
    if len(date_token) != 8 or not date_token.isdigit():
        return ""
    date_text = f"{date_token[:4]}-{date_token[4:6]}-{date_token[6:8]}"
    time_token = str(metadata.get("time_token") or "")
    if len(time_token) != 6 or not time_token.isdigit():
        return date_text
    return f"{date_text}T{time_token[:2]}:{time_token[2:4]}:{time_token[4:6]}"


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
