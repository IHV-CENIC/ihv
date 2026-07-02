"""Structured set-report assembly for the unsorted-media sorter.

This module owns full set report assembly. Block-mix policy lives in
:mod:`ihv_sorter.set_report_block_mix`, chunk/destination payloads live in
:mod:`ihv_sorter.set_report_chunks`, lower-level record-shape helpers live in
:mod:`ihv_sorter.set_report_records`, GPS seam policy lives in
:mod:`ihv_sorter.set_report_gps_seam`, nearest-block review fields live in
:mod:`ihv_sorter.set_report_nearest`, position payloads live in
:mod:`ihv_sorter.set_report_positions`, and M3M waypoint policy lives in
:mod:`ihv_sorter.set_report_waypoints`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ihv_sorter import (
    set_report_assignment_summary,
    set_report_block_mix,
    set_report_chunks,
    set_report_gps_seam,
    set_report_nearest,
    set_report_positions,
    set_report_records,
    set_report_waypoints,
)
from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_date_resolution import SetDateInfo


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
    primary_block, block_mix, routing_note = set_report_block_mix.summarize_block_mix(
        media_set,
        assignments,
    )
    gps_seam = None
    if media_set.mode == "folder-set":
        gps_seam = set_report_gps_seam.build_folder_gps_seam_summary(
            assignments,
            block_order,
            media_set.media_files,
        )

    assignment_stats = set_report_assignment_summary.build_assignment_stats(assignments)
    gps_warnings = set_report_assignment_summary.collect_gps_warnings(assignments)
    record = set_report_records.build_base_set_report_record(unsorted_root, media_set)
    record.update(
        {
            "assigned_blocks": block_mix,
            "primary_block": primary_block,
            "files_analyzed": len(assignments),
            "set_date": set_date_info.created_date,
            "set_created": set_report_records.build_set_created_record(set_date_info),
            "destination": set_report_chunks.build_destination_path(
                media_set,
                primary_block,
                set_date_info.created_date,
            ),
            "routing_note": routing_note,
            "gps_seam": gps_seam,
            "filename_chunks": set_report_chunks.build_filename_chunk_records(
                media_set,
                assignments,
                set_date=set_date_info.created_date,
            ),
            "assignment_stats": assignment_stats,
            "inferred_assignments": assignment_stats["inferred_assignments"],
            "gps_warnings": gps_warnings,
        }
    )
    record["nearest_unknown_block"] = set_report_nearest.nearest_unknown_block_record(
        assignments
    )

    if media_set.mode == "i360-video-set" and assignments:
        record["video_point_chunks"] = set_report_chunks.build_video_point_chunk_records(
            assignments
        )

    if media_set.source.lower() == "m3m" and media_set.mode == "folder-set":
        record["waypoint_1"] = set_report_waypoints.build_m3m_waypoint_1_record(
            waypoint_1_point
        )

    waypoint_1_in_zone = set_report_waypoints.waypoint_1_is_in_zone(record)
    start_position, end_position = set_report_positions.build_set_position_records(
        assignments,
        skip_first_for_start=waypoint_1_in_zone,
    )
    if start_position is not None:
        record["start_position"] = start_position
    if end_position is not None:
        record["end_position"] = end_position

    return record


def build_failed_set_report_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    error: Exception,
) -> dict[str, Any]:
    """Build a placeholder report record for a set that failed mid-processing.

    Args:
        media_set: The media set that failed.
        unsorted_root: Root directory used to compute the relative set path.
        error: The exception that caused the failure.

    Returns:
        A structured set report record with status "failed".
    """
    record = set_report_records.build_base_set_report_record(unsorted_root, media_set)
    record.update({"status": "failed", "error": str(error)})
    return record
