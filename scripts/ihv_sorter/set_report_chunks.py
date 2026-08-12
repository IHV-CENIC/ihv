"""Destination and chunk-record helpers for sorter set reports.

Only destination and chunk builders are public here; nearest-block display helpers remain
private to their canonical owner.
"""

from __future__ import annotations

from typing import Any

import scripts.ihv_sorter.set_report_nearest as _set_report_nearest
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.models import FileAssignment, MediaSet
from scripts.ihv_sorter.set_report_ranges import compress_value_ranges


def build_destination_path(
    media_set: MediaSet,
    block_label: str,
    set_date: str,
    *,
    file_name: str | None = None,
) -> str:
    """Build the destination path for a set or chunk.

    Args:
        media_set: Media set being routed.
        block_label: Primary or chunk block label.
        set_date: Resolved set date string.
        file_name: Optional file name for a chunk-level destination.

    Returns:
        Report destination path rooted under ``IHV_BLOCKS``.
    """
    source = media_set.source.upper()
    block = block_label if block_label else UNKNOWN_BLOCK
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    elif media_set.mode == "mini-timestamp-set" and file_name is None:
        leaf = media_set.set_path.name
    else:
        leaf = file_name or media_set.media_files[0].name
    return f"IHV_BLOCKS/{block}/{set_date}/{source}/{leaf}"


def build_filename_chunk_records(
    media_set: MediaSet,
    assignments: list[FileAssignment],
    *,
    set_date: str,
) -> list[dict[str, Any]]:
    """Build filename-chunk records for a set report.

    Args:
        media_set: Media set being reported.
        assignments: File assignments in report order.
        set_date: Resolved set date string.

    Returns:
        Chunk payloads with stable file ranges, block labels, counts, destinations, and
        nearest-block review fields when unknown GPS points have nearby block evidence.
    """
    records: list[dict[str, Any]] = []
    for start_idx, end_idx, block, count in compress_value_ranges(
        assignments,
        get_value=lambda assignment: assignment.dominant_block,
    ):
        chunk: dict[str, Any] = {
            "start": assignments[start_idx - 1].file_name,
            "end": assignments[end_idx - 1].file_name,
            "block": block,
            "count": count,
            "destination": build_destination_path(
                media_set,
                block,
                set_date,
                file_name=assignments[start_idx - 1].file_name,
            ),
        }
        if block == UNKNOWN_BLOCK:
            chunk_assignments = assignments[start_idx - 1 : end_idx]
            nearest_block = _set_report_nearest.nearest_assignment_block(chunk_assignments)
            if nearest_block is not None:
                chunk.update(
                    _set_report_nearest.nearest_block_display_payload(
                        nearest_block,
                        include_display=any(
                            assignment.point_count > 0 for assignment in chunk_assignments
                        ),
                    )
                )
        records.append(chunk)
    return records


def build_video_point_chunk_records(assignments: list[FileAssignment]) -> list[dict[str, Any]]:
    """Build video-point chunk records for a set report.

    Args:
        assignments: File assignments for one i360 video set.

    Returns:
        Point-range payloads grouped by block label.
    """
    if not assignments:
        return []

    nearest_block = None
    if assignments[0].point_count > 0:
        nearest_block = _set_report_nearest.nearest_assignment_block(assignments[:1])

    records: list[dict[str, Any]] = []
    for start_idx, end_idx, block, count in compress_value_ranges(
        assignments[0].point_blocks,
        get_value=lambda label: label,
    ):
        record: dict[str, Any] = {
            "start": start_idx,
            "end": end_idx,
            "block": block,
            "count": count,
        }
        if block == UNKNOWN_BLOCK and nearest_block is not None:
            record.update(_set_report_nearest.nearest_block_display_payload(nearest_block))
        records.append(record)
    return records


__all__ = [
    "build_destination_path",
    "build_filename_chunk_records",
    "build_video_point_chunk_records",
]
