"""Row assembly helpers for unsorted-media operator review tables."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any, Mapping, Sequence

from map.ingestion.report_set_duplicates import (
    duplicate_review_row_id,
    duplicate_set_contexts,
)
from map.ingestion.report_sets import report_relative_set_path, report_set_id
from map.ingestion.review_table_cells import compact_json_cell
from map.ingestion.review_table_gps import build_review_gps_cells
from map.ingestion.review_table_split_rows import (
    SPLIT_REVIEW_TABLE_COLUMNS,
    empty_split_cells,
    split_review_rows,
)
from map.ingestion.spatial_route_boundaries import (
    ROUTE_BOUNDARY_KIND,
    is_big_route_boundary,
)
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
    "source_set_row_count",
    "source_set_row_index",
    "relative_set_path",
    "duplicate_set_count",
    "duplicate_set_index",
    "duplicate_set_same_block",
    "duplicate_set_block_id",
    "duplicate_set_paths",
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
    *SPLIT_REVIEW_TABLE_COLUMNS,
]


def build_review_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return sorted compact review-table rows from an unsorted intake report."""

    review_by_set = {report_set_id(item): item for item in report.get("review_queue", [])}
    sets = list(report.get("sets", []))
    duplicate_contexts = duplicate_set_contexts(sets)
    rows = []
    for index, item in enumerate(sets):
        base_row = _review_row(item, review_by_set, duplicate_contexts.get(index))
        rows.extend(split_review_rows(base_row, item) or [base_row])
    rows.sort(key=_sort_key)
    return annotate_source_set_row_counts(rows)


def annotate_source_set_row_counts(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return rows tagged with their generated row count per source set path."""

    source_keys = [_source_set_key(item) for item in rows]
    source_counts = Counter(source_keys)
    source_indexes: Counter[str] = Counter()
    annotated: list[dict[str, Any]] = []
    for item, source_key in zip(rows, source_keys, strict=True):
        source_indexes[source_key] += 1
        row = dict(item)
        row["source_set_row_count"] = source_counts[source_key]
        row["source_set_row_index"] = source_indexes[source_key]
        annotated.append(row)
    return annotated


def summarize_review_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return row- and source-set-count summary values for review-table artifacts."""

    row_list = list(rows)
    source_set_keys = [_source_set_key(item) for item in row_list]
    source_set_count = len({key for key in source_set_keys if key})
    big_route_rows_by_block: Counter[str] = Counter()
    big_route_sets_by_block: dict[str, set[str]] = defaultdict(set)
    for item, source_key in zip(row_list, source_set_keys, strict=True):
        if not _is_big_route_boundary_best_fit(item):
            continue
        block_id = str(item.get("best_fit_block_id") or "")
        big_route_rows_by_block[block_id] += 1
        if source_key:
            big_route_sets_by_block[block_id].add(source_key)
    return {
        "row_count": len(row_list),
        "source_set_count": source_set_count,
        "review_row_count": sum(
            1 for item in row_list if item["sorting_status"] != "ready"
        ),
        "review_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: item["sorting_status"] != "ready",
        ),
        "ready_row_count": sum(1 for item in row_list if item["sorting_status"] == "ready"),
        "ready_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: item["sorting_status"] == "ready",
        ),
        "multi_row_source_set_count": sum(
            1
            for source_key, count in Counter(source_set_keys).items()
            if source_key and count > 1
        ),
        "split_row_count": sum(1 for item in row_list if _is_split_row(item)),
        "split_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            _is_split_row,
        ),
        "route_boundary_best_fit_row_count": sum(
            1 for item in row_list if _is_route_boundary_best_fit(item)
        ),
        "route_boundary_best_fit_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            _is_route_boundary_best_fit,
        ),
        "big_route_boundary_best_fit_row_count": sum(big_route_rows_by_block.values()),
        "big_route_boundary_best_fit_source_set_count": len(
            {
                source_key
                for item, source_key in zip(row_list, source_set_keys, strict=True)
                if source_key and _is_big_route_boundary_best_fit(item)
            }
        ),
        "big_route_boundary_best_fit_rows_by_block": dict(
            sorted(big_route_rows_by_block.items())
        ),
        "big_route_boundary_best_fit_source_sets_by_block": {
            block_id: len(source_keys)
            for block_id, source_keys in sorted(big_route_sets_by_block.items())
        },
    }


def _review_row(
    item: Mapping[str, Any],
    review_by_set: Mapping[str, Mapping[str, Any]],
    duplicate_context: Mapping[str, Any] | None,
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
    relative_set_path = report_relative_set_path(item)
    return {
        "priority": str(review.get("priority") or "ready"),
        "review_row_id": duplicate_review_row_id(
            set_id=set_id,
            relative_set_path=relative_set_path,
            duplicate_context=duplicate_context,
        ),
        "set_id": set_id,
        "source_set_id": set_id,
        "relative_set_path": relative_set_path,
        **_duplicate_cells(duplicate_context),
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
        **empty_split_cells(),
    }


def _duplicate_cells(duplicate_context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return operator-facing duplicate-set evidence cells."""

    if not duplicate_context:
        return {
            "duplicate_set_count": "",
            "duplicate_set_index": "",
            "duplicate_set_same_block": "",
            "duplicate_set_block_id": "",
            "duplicate_set_paths": "",
        }
    return {
        "duplicate_set_count": duplicate_context.get("duplicate_set_count") or "",
        "duplicate_set_index": duplicate_context.get("duplicate_set_index") or "",
        "duplicate_set_same_block": (
            "yes" if duplicate_context.get("duplicate_set_same_block") else "no"
        ),
        "duplicate_set_block_id": str(duplicate_context.get("duplicate_set_block_id") or ""),
        "duplicate_set_paths": compact_json_cell(
            duplicate_context.get("duplicate_set_paths") or []
        ),
    }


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


def _source_set_key(item: Mapping[str, Any]) -> str:
    """Return the original source-set key used for row-vs-set reporting."""

    return (
        report_relative_set_path(item)
        or str(item.get("source_set_id") or "")
        or report_set_id(item)
        or str(item.get("review_row_id") or "")
    )


def _source_set_count(
    rows: Sequence[Mapping[str, Any]],
    source_set_keys: Sequence[str],
    predicate: Callable[[Mapping[str, Any]], bool],
) -> int:
    """Return unique source-set count for rows matching ``predicate``."""

    return len(
        {
            source_key
            for item, source_key in zip(rows, source_set_keys, strict=True)
            if source_key and predicate(item)
        }
    )


def _is_split_row(item: Mapping[str, Any]) -> bool:
    """Return whether a generated review row came from a split candidate."""

    return str(item.get("split_section_index") or "").strip() != ""


def _is_route_boundary_best_fit(item: Mapping[str, Any]) -> bool:
    """Return whether the row's best fit is a route boundary."""

    return str(item.get("best_fit_kind") or "") == ROUTE_BOUNDARY_KIND


def _is_big_route_boundary_best_fit(item: Mapping[str, Any]) -> bool:
    """Return whether the row's best fit is a Big-number route boundary."""

    block_id = str(item.get("best_fit_block_id") or "")
    return _is_route_boundary_best_fit(item) and is_big_route_boundary(block_id)


__all__ = [
    "REVIEW_TABLE_COLUMNS",
    "annotate_source_set_row_counts",
    "build_review_rows",
    "summarize_review_rows",
]
