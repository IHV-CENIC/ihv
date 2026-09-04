"""Orchestrate operator review-table rows from flattened set evidence.

This module owns the stable review-table schema, duplicate-context lookup, split-row fan-out,
ordering, and source-row count annotation. Base evidence and operator-cell construction live in
:mod:`map.ingestion.review_table_base_rows`.
"""

from __future__ import annotations

from typing import Any as _Any, Mapping as _Mapping

from map.ingestion.report_set_duplicates import (
    duplicate_set_contexts as _duplicate_set_contexts,
)
from map.ingestion.report_sets import (
    report_relative_set_path as _report_relative_set_path,
    report_set_id as _report_set_id,
)
from map.ingestion.review_table_base_rows import (
    build_base_review_row as _build_base_review_row,
)
from map.ingestion.review_table_split_cells import (
    SPLIT_REVIEW_TABLE_COLUMNS as _SPLIT_REVIEW_TABLE_COLUMNS,
)
from map.ingestion.review_table_split_rows import (
    split_review_rows as _split_review_rows,
)
from map.ingestion.review_table_summary import (
    annotate_source_set_row_counts as _annotate_source_set_row_counts,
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
    "duplicate_classification",
    "duplicate_set_paths",
    "source",
    "type",
    "first_timestamp",
    "last_timestamp",
    "asset_class",
    "sorting_status",
    "review_categories",
    "set_flags",
    "reasons",
    "block_id",
    "suggested_block_id",
    "route_boundary_id",
    "suggested_route_boundary_id",
    "best_fit_block_id",
    "best_fit_route_boundary_id",
    "best_fit_boundary_type",
    "best_fit_confidence",
    "best_fit_identity_confidence",
    "best_fit_identity",
    "best_fit_coverage_completeness",
    "best_fit_coverage",
    "assignment_confidence",
    "block_counts",
    "route_boundary_counts",
    "contained_field_blocks",
    "contained_route_boundaries",
    "combination_candidate_blocks",
    "combination_candidate_sets",
    "mixed_split_blocks",
    "route_continuation_boundary",
    "route_continuation_sets",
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
    *_SPLIT_REVIEW_TABLE_COLUMNS,
]


def build_review_rows(report: _Mapping[str, _Any]) -> list[dict[str, _Any]]:
    """Return sorted compact review-table rows from an unsorted intake report.

    Args:
        report: Intake report containing source sets and optional queued review evidence.

    Returns:
        Stable rows after duplicate annotation, approved split fan-out, and row counts.
    """

    review_by_set = {_report_set_id(item): item for item in report.get("review_queue", [])}
    sets = list(report.get("sets", []))
    duplicate_contexts = _duplicate_set_contexts(sets)
    rows: list[dict[str, _Any]] = []
    for index, item in enumerate(sets):
        base_row = _build_base_review_row(
            item,
            review_by_set,
            duplicate_contexts.get(index),
        )
        rows.extend(_split_review_rows(base_row, item) or [base_row])
    rows.sort(key=_sort_key)
    return _annotate_source_set_row_counts(rows)


def _sort_key(item: _Mapping[str, _Any]) -> tuple[int, str, str]:
    """Return the stable sort key for review-table rows."""

    priority_rank = {"high": 0, "normal": 1, "ready": 2}
    return (
        priority_rank.get(str(item.get("priority") or ""), 3),
        str(item.get("sorting_status") or ""),
        _report_relative_set_path(item),
    )


__all__ = [
    "REVIEW_TABLE_COLUMNS",
    "build_review_rows",
]
