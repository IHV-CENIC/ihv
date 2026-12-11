"""Build complete operator review rows with private split admission and fan-out.

Own duplicate context, normal-row fallback, split eligibility, identities and
destinations, stable ordering and source counts. Base evidence cells, split-cell
serialization, summaries and rendering retain independent contracts."""

from __future__ import annotations
from typing import Any as _Any, Mapping as _Mapping
from ingestion.media.report_set_duplicates import (
    duplicate_set_contexts as _duplicate_set_contexts,
)
from ingestion.contracts.report_sets import (
    report_relative_set_path as _report_relative_set_path,
    report_set_id as _report_set_id,
)
from ingestion.review.review_table_base_rows import (
    build_base_review_row as _build_base_review_row,
)
from ingestion.review.review_table_split_cells import (
    SPLIT_REVIEW_TABLE_COLUMNS as _SPLIT_REVIEW_TABLE_COLUMNS,
    split_section_cells as _split_section_cells,
)
from ingestion.review.review_table_summary import (
    annotate_source_set_row_counts as _annotate_source_set_row_counts,
)
from ingestion.storage.prefixes import sorted_location_prefix as _sorted_location_prefix
from collections import Counter
from ingestion.review.review_table_cells import compact_json_cell as _compact_json_cell
from ingestion.spatial.spatial_kml import UGCS_ROUTE_BOUNDARY_TYPE
from ingestion.spatial.spatial_capture_boundary_policy import SINGLE_BLOCK_SOURCE_TOKENS
from ingestion.contracts.split_candidate_policy import SplitCandidatePolicy
from common.io.json_helpers import mapping_or_empty as _mapping
from common.values.numeric_values import positive_int_or_zero as _positive_int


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
        Stable rows after duplicate annotation, admitted split fan-out, and row counts.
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
        rows.extend(_review_rows_for_set(base_row, item))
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


def _review_rows_for_set(
    base_row: dict[str, _Any],
    item: _Mapping[str, _Any],
) -> list[dict[str, _Any]]:
    """Return admitted split rows or the original base row for an intake set.

    Args:
        base_row: Flattened review-table row for the original intake set.
        item: Intake set payload that may contain an ``extracted_metadata.split_candidate``
            section.

    Returns:
        One high-priority row per admitted split section. Rejected split evidence
        returns the original base-row dictionary as the sole row.
    """

    metadata = dict(item.get("extracted_metadata") or {})
    split_candidate = metadata.get("split_candidate")
    if not isinstance(split_candidate, _Mapping) or not split_candidate.get("candidate"):
        return [base_row]
    settings = SplitCandidatePolicy()
    if _single_block_source_row(base_row):
        return [base_row]
    if _route_boundary_best_fit_row(base_row):
        return [base_row]
    if _dominant_field_block_payload(split_candidate):
        return [base_row]
    sections = [
        section
        for section in split_candidate.get("sections") or []
        if isinstance(section, _Mapping)
    ]
    if len(sections) < 2:
        return [base_row]
    if len(sections) > settings.max_split_section_count:
        return [base_row]

    rows: list[dict[str, _Any]] = []
    section_block_counts = Counter(str(section.get("block_id") or "") for section in sections)
    blocks = ", ".join(str(block) for block in split_candidate.get("blocks") or [])
    message = str(split_candidate.get("message") or "").strip()
    base_reasons = str(base_row.get("reasons") or "")
    route_boundary_blocks = _compact_json_cell(
        split_candidate.get("route_boundary_counts") or {}
    )
    shared_context = _mapping(split_candidate.get("shared_context"))
    for index, section in enumerate(sections, start=1):
        block_id = str(section.get("block_id") or "")
        row = dict(base_row)
        row.update(
            {
                "review_row_id": _split_review_row_id(
                    base_row.get("review_row_id"),
                    block_id,
                    index,
                    section_block_counts[block_id],
                ),
                "priority": "high",
                "sorting_status": "needs_split",
                "review_categories": _append_category(
                    str(base_row.get("review_categories") or ""),
                    "split_candidate",
                ),
                "reasons": _split_reasons(base_reasons, message),
                "block_id": block_id,
                "suggested_block_id": block_id,
                "destination_uri": _split_destination_uri(row, item, block_id),
                **_split_section_cells(
                    split_candidate,
                    section,
                    shared_context,
                    blocks,
                    route_boundary_blocks,
                    index,
                    block_id,
                ),
            }
        )
        rows.append(row)
    return rows


def _split_review_row_id(
    base_review_row_id: _Any,
    block_id: str,
    section_index: int,
    section_block_count: int,
) -> str:
    """Return the decision-sheet identity for one admitted split section.

    Args:
        base_review_row_id: Parent row identity, normalized to text.
        block_id: Destination block of this section.
        section_index: One-based position among all admitted sections.
        section_block_count: Number of admitted sections for this block.

    Returns:
        A block-only suffix when the block has at most one section. Repeated
        blocks also include the zero-padded three-digit section index.
    """

    base_id = str(base_review_row_id or "")
    if section_block_count <= 1:
        return f"{base_id}::split::{block_id}"
    return f"{base_id}::split::{section_index:03d}::{block_id}"


def _dominant_field_block_payload(split_candidate: _Mapping[str, _Any]) -> bool:
    """Return whether a stale split payload really represents one dominant field block."""

    block_counts = {
        str(block_id): _positive_int(count)
        for block_id, count in dict(split_candidate.get("block_counts") or {}).items()
        if str(block_id).strip()
    }
    if len(block_counts) < 2:
        return False
    point_count = _positive_int(split_candidate.get("point_count"))
    if point_count <= 0:
        point_count = _positive_int(split_candidate.get("matched_point_count"))
    return SplitCandidatePolicy().dominant_field_block(block_counts, point_count) is not None


def _route_boundary_best_fit_row(base_row: _Mapping[str, _Any]) -> bool:
    """Return whether this set is currently best represented by a route boundary."""

    return str(base_row.get("best_fit_boundary_type") or "") == UGCS_ROUTE_BOUNDARY_TYPE


def _single_block_source_row(base_row: _Mapping[str, _Any]) -> bool:
    """Return whether this source is restricted to one block per output set."""

    return str(base_row.get("source") or "").strip().lower() in SINGLE_BLOCK_SOURCE_TOKENS


def _append_category(existing: str, category: str) -> str:
    """Append a review category while preserving existing category order.

    Args:
        existing: Comma-separated review categories from the base row.
        category: Category to append when absent.

    Returns:
        Existing nonempty entries in their original order, including duplicates.
        Append ``category`` only when it is absent.
    """

    values = [value.strip() for value in existing.split(",") if value.strip()]
    if category not in values:
        values.append(category)
    return ", ".join(values)


def _split_reasons(base_reasons: str, message: str) -> str:
    """Merge base review reasons with the split-candidate operator message.

    Args:
        base_reasons: Existing semicolon-separated reasons from the base row.
        message: Split-candidate message to append when present.

    Returns:
        A semicolon-separated reason string for the split row.
    """

    return "; ".join(item for item in (base_reasons, message) if item)


def _split_destination_uri(
    row: _Mapping[str, _Any],
    item: _Mapping[str, _Any],
    block_id: str,
) -> str:
    """Return the target destination URI for one split section.

    Args:
        row: Base row being converted into a split row.
        item: Intake set payload with optional sorting-candidate metadata.
        block_id: Target field block for the split section.

    Returns:
        A destination URI with ``/BLOCKS/_review/`` rewritten to the split block when that
        review placeholder is present. Other destinations are returned unchanged.
    """

    candidate = dict(item.get("sorting_candidate") or {})
    destination = str(row.get("destination_uri") or candidate.get("destination_uri") or "")
    if "/BLOCKS/_review/" in destination:
        root, tail = destination.split("/BLOCKS/_review/", 1)
        return _sorted_location_prefix(root + "/BLOCKS", block_id) + tail
    return destination


__all__ = ["REVIEW_TABLE_COLUMNS", "build_review_rows"]
