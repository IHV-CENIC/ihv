"""Expand unsorted review-table rows for split-candidate evidence."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from map.ingestion.review_table_cells import compact_json_cell
from map.ingestion.spatial_route_boundaries import ROUTE_BOUNDARY_KIND, is_route_boundary
from map.ingestion.split_candidate_policy import SplitCandidatePolicy
from map.ingestion.review_table_split_cells import split_section_cells as _split_section_cells


def split_review_rows(
    base_row: Mapping[str, Any],
    item: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return split-specific review rows for an intake set when it is splittable.

    Args:
        base_row: Flattened review-table row for the original intake set.
        item: Intake set payload that may contain an ``extracted_metadata.split_candidate``
            section.

    Returns:
        One high-priority review row per split section, or an empty list when the set has no
        actionable split candidate.
    """

    metadata = dict(item.get("extracted_metadata") or {})
    split_candidate = metadata.get("split_candidate")
    if not isinstance(split_candidate, Mapping) or not split_candidate.get("candidate"):
        return []
    settings = SplitCandidatePolicy()
    if _i360_row(base_row):
        return []
    if _route_boundary_best_fit_row(base_row):
        return []
    if _dominant_field_block_payload(split_candidate):
        return []
    sections = [
        section
        for section in split_candidate.get("sections") or []
        if isinstance(section, Mapping)
    ]
    if len(sections) < 2:
        return []
    if len(sections) > settings.max_split_section_count:
        return []

    rows: list[dict[str, Any]] = []
    section_block_counts = Counter(str(section.get("block_id") or "") for section in sections)
    blocks = ", ".join(str(block) for block in split_candidate.get("blocks") or [])
    message = str(split_candidate.get("message") or "").strip()
    base_reasons = str(base_row.get("reasons") or "")
    route_boundary_blocks = compact_json_cell(
        split_candidate.get("route_boundary_block_counts") or {}
    )
    shared_context = _shared_context(split_candidate)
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
    base_review_row_id: Any,
    block_id: str,
    section_index: int,
    section_block_count: int,
) -> str:
    """Return a decision-sheet key for one split section."""

    base_id = str(base_review_row_id or "")
    if section_block_count <= 1:
        return f"{base_id}::split::{block_id}"
    return f"{base_id}::split::{section_index:03d}::{block_id}"


def _dominant_field_block_payload(split_candidate: Mapping[str, Any]) -> bool:
    """Return whether a stale split payload really represents one dominant field block."""

    block_counts = {
        str(block_id): _positive_int(count)
        for block_id, count in dict(split_candidate.get("block_counts") or {}).items()
        if str(block_id).strip() and not is_route_boundary(str(block_id))
    }
    if len(block_counts) < 2:
        return False
    point_count = _positive_int(split_candidate.get("point_count"))
    if point_count <= 0:
        point_count = _positive_int(split_candidate.get("matched_point_count"))
    return SplitCandidatePolicy().dominant_field_block(block_counts, point_count) is not None


def _route_boundary_best_fit_row(base_row: Mapping[str, Any]) -> bool:
    """Return whether this set is currently best represented by a route boundary."""

    return str(base_row.get("best_fit_kind") or "") == ROUTE_BOUNDARY_KIND


def _i360_row(base_row: Mapping[str, Any]) -> bool:
    """Return whether this review row came from an I360/Insta360 source."""

    return str(base_row.get("source") or "").strip().lower() in {"i360", "insta360"}


def _shared_context(split_candidate: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the shared split context mapping when present.

    Args:
        split_candidate: Split-candidate metadata payload.

    Returns:
        The ``shared_context`` mapping, or an empty mapping for absent or malformed payloads.
    """

    shared_context = split_candidate.get("shared_context")
    return shared_context if isinstance(shared_context, Mapping) else {}


def _append_category(existing: str, category: str) -> str:
    """Append a review category while preserving existing category order.

    Args:
        existing: Comma-separated review categories from the base row.
        category: Category to append when absent.

    Returns:
        A comma-separated category list containing ``category`` exactly once.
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
    row: Mapping[str, Any],
    item: Mapping[str, Any],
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
        return destination.replace("/BLOCKS/_review/", f"/BLOCKS/{block_id}/", 1)
    return destination


def _positive_int(value: Any) -> int:
    """Return a positive integer from a payload value, or zero."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


__all__ = [
    "split_review_rows",
]
