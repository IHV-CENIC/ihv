"""Structured successful-set report assembly for the unsorted-media sorter.

This module owns full successful set report assembly. Failed-set placeholder records live in
:mod:`scripts.ihv_sorter.set_report_failures`. Block-mix policy lives in
:mod:`scripts.ihv_sorter.set_report_block_mix`, chunk/destination payloads live in
:mod:`scripts.ihv_sorter.set_report_chunks`, lower-level record-shape helpers live in
:mod:`scripts.ihv_sorter.set_report_records`, GPS seam policy lives in
:mod:`scripts.ihv_sorter.set_report_gps_seam`, nearest-block review fields live in
:mod:`scripts.ihv_sorter.set_report_nearest`, position payloads live in
:mod:`scripts.ihv_sorter.set_report_positions`, and M3M waypoint policy lives in
:mod:`scripts.ihv_sorter.set_report_waypoints`.

Only :func:`build_set_report_record` is part of this module's public surface; the specialized
report helpers remain private implementation dependencies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import scripts.ihv_sorter.set_report_assignment_summary as _set_report_assignment_summary
import scripts.ihv_sorter.set_report_block_mix as _set_report_block_mix
import scripts.ihv_sorter.set_report_chunks as _set_report_chunks
import scripts.ihv_sorter.set_report_gps_seam as _set_report_gps_seam
import scripts.ihv_sorter.set_report_nearest as _set_report_nearest
import scripts.ihv_sorter.set_report_positions as _set_report_positions
import scripts.ihv_sorter.set_report_records as _set_report_records
import scripts.ihv_sorter.set_report_waypoints as _set_report_waypoints
from scripts.ihv_sorter.models import FileAssignment, MediaSet
from scripts.ihv_sorter.set_date_resolution import SetDateInfo


def build_set_report_record(
    unsorted_root: Path,
    media_set: MediaSet,
    assignments: list[FileAssignment],
    set_date_info: SetDateInfo,
    block_order: dict[str, int] | None = None,
    waypoint_1_point: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Build the structured report record for one media set.

    Args:
        unsorted_root: Root directory for unsorted media.
        media_set: Media set being reported.
        assignments: File assignments for the set.
        set_date_info: Resolved set-date information.
        block_order: Optional block ordering map.
        waypoint_1_point: Optional first-file GPS point used for the M3M
            waypoint-1 check. Only consumed for M3M folder-sets.

    Returns:
        A JSON-serializable report record for the set.
    """
    primary_block, block_mix, routing_note = _set_report_block_mix.summarize_block_mix(
        media_set,
        assignments,
    )
    gps_seam = None
    if media_set.mode == "folder-set":
        gps_seam = _set_report_gps_seam.build_folder_gps_seam_summary(
            assignments,
            block_order,
            media_set.media_files,
        )

    assignment_stats = _set_report_assignment_summary.build_assignment_stats(assignments)
    gps_warnings = _set_report_assignment_summary.collect_gps_warnings(assignments)
    record = _set_report_records.build_base_set_report_record(unsorted_root, media_set)
    record.update(
        {
            "assigned_blocks": block_mix,
            "primary_block": primary_block,
            "files_analyzed": len(assignments),
            "set_date": set_date_info.created_date,
            "set_created": _set_report_records.build_set_created_record(set_date_info),
            "destination": _set_report_chunks.build_destination_path(
                media_set,
                primary_block,
                set_date_info.created_date,
            ),
            "routing_note": routing_note,
            "gps_seam": gps_seam,
            "filename_chunks": _set_report_chunks.build_filename_chunk_records(
                media_set,
                assignments,
                set_date=set_date_info.created_date,
            ),
            "assignment_stats": assignment_stats,
            "inferred_assignments": assignment_stats["inferred_assignments"],
            "gps_warnings": gps_warnings,
        }
    )
    record["nearest_unknown_block"] = _set_report_nearest.nearest_unknown_block_record(
        assignments
    )

    if media_set.mode == "i360-video-set" and assignments:
        record["video_point_chunks"] = _set_report_chunks.build_video_point_chunk_records(
            assignments
        )

    if media_set.source.lower() == "m3m" and media_set.mode == "folder-set":
        record["waypoint_1"] = _set_report_waypoints.build_m3m_waypoint_1_record(
            waypoint_1_point
        )

    waypoint_1_in_zone = _set_report_waypoints.waypoint_1_is_in_zone(record)
    start_position, end_position = _set_report_positions.build_set_position_records(
        assignments,
        skip_first_for_start=waypoint_1_in_zone,
    )
    if start_position is not None:
        record["start_position"] = start_position
    if end_position is not None:
        record["end_position"] = end_position

    return record


__all__ = [
    "build_set_report_record",
]
