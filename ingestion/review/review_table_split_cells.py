"""Serialize split-candidate evidence into operator review-table cells."""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.review.review_table_cells import compact_json_cell


SPLIT_REVIEW_TABLE_COLUMNS = [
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


def empty_split_cells() -> dict[str, Any]:
    """Return blank split-candidate cells for a non-split review row.

    Returns:
        Empty values for every split-related review-table column.
    """

    return {column: "" for column in SPLIT_REVIEW_TABLE_COLUMNS}


def split_section_cells(
    split_candidate: Mapping[str, Any],
    section: Mapping[str, Any],
    shared_context: Mapping[str, Any],
    blocks: str,
    route_boundary_blocks: str,
    index: int,
    block_id: str,
) -> dict[str, Any]:
    """Return split evidence cells for one section.

    Args:
        split_candidate: Split-candidate metadata payload.
        section: One section from ``split_candidate.sections``.
        shared_context: Shared home-point or sidecar context that applies to all split rows.
        blocks: Rendered list of target split blocks.
        route_boundary_blocks: Compact JSON cell for overlapping route-boundary evidence.
        index: One-based section index.
        block_id: Target block id for the section.

    Returns:
        Split action, timing, media-count, shared-context, and route-boundary cells for the
        section.
    """

    return {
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
        "split_primary_media_file_count": int(section.get("primary_media_file_count") or 0),
        "split_shared_context_blocks": compact_json_cell(
            shared_context.get("block_counts") or {}
        ),
        "split_shared_context_media_file_count": int(
            shared_context.get("media_file_count") or 0
        ),
        "split_shared_context_point_count": int(shared_context.get("point_count") or 0),
        "split_duplicated_sidecar_file_count": int(
            split_candidate.get("duplicated_sidecar_file_count") or 0
        ),
        "split_route_boundary_blocks": route_boundary_blocks,
        "split_route_boundary_point_count": int(
            split_candidate.get("route_boundary_point_count") or 0
        ),
    }


__all__ = ["SPLIT_REVIEW_TABLE_COLUMNS", "empty_split_cells", "split_section_cells"]
