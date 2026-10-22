"""Assemble complete successful-set records for the unsorted-media sorter.

Own assignment counts, GPS warnings, M3M launch-marker handling, and set positions.
Shared record defaults, block-mix decisions, chunk payloads, and GPS seam analysis
remain with their dedicated owners. Failed-set placeholders have a separate owner.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import ingestion.sorter.set_report_block_mix as _set_report_block_mix
import ingestion.sorter.set_report_chunks as _set_report_chunks
import ingestion.sorter.set_report_gps_seam as _set_report_gps_seam
import ingestion.sorter.set_report_nearest as _set_report_nearest
import ingestion.sorter.set_report_records as _set_report_records
from ingestion.sorter.block_hit_summaries import UNKNOWN_BLOCK as _UNKNOWN_BLOCK
from ingestion.sorter.models import FileAssignment, MediaSet
from ingestion.sorter.set_date_resolution import SetDateInfo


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

    assignment_stats = _build_assignment_stats(assignments)
    gps_warnings = _collect_gps_warnings(assignments)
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
        record["waypoint_1"] = _build_m3m_waypoint_1_record(waypoint_1_point)

    waypoint_1_in_zone = _waypoint_1_is_in_zone(record)
    start_position, end_position = _build_set_position_records(
        assignments,
        skip_first_for_start=waypoint_1_in_zone,
    )
    if start_position is not None:
        record["start_position"] = start_position
    if end_position is not None:
        record["end_position"] = end_position

    return record


def _build_assignment_stats(assignments: Sequence[FileAssignment]) -> dict[str, int]:
    """Build direct, inferred, and unknown assignment counts for one set.

    Args:
        assignments: File assignments for the set report.

    Returns:
        Report-ready assignment counters keyed by stable JSON field names.
    """
    direct_assignments = sum(
        1 for assignment in assignments if not assignment.derived_from_file
    )
    inferred_assignments = len(assignments) - direct_assignments
    unknown_assignments = sum(
        1 for assignment in assignments if assignment.dominant_block == _UNKNOWN_BLOCK
    )
    return {
        "direct_assignments": direct_assignments,
        "inferred_assignments": inferred_assignments,
        "unknown_assignments": unknown_assignments,
    }


def _collect_gps_warnings(assignments: Sequence[FileAssignment]) -> list[str]:
    """Collect sorted unique GPS warning messages across set assignments.

    Args:
        assignments: File assignments for the set report.

    Returns:
        Sorted warning strings with empty messages removed.
    """
    return sorted(
        {
            warning
            for assignment in assignments
            for warning in assignment.gps_warnings
            if warning
        }
    )


def _build_set_position_records(
    assignments: list[FileAssignment],
    *,
    skip_first_for_start: bool = False,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return start and end position records from GPS-bearing assignments.

    Args:
        assignments: File assignments for one media set.
        skip_first_for_start: Whether to skip the first GPS-bearing assignment when there
            is another GPS point available. M3M waypoint-1 handling uses this to omit the
            launch marker from the start-position payload.

    Returns:
        Start and end position records, or ``None`` values when no assignment has GPS.
    """
    gps_assignments = [
        assignment for assignment in assignments if assignment.gps_point is not None
    ]
    if not gps_assignments:
        return None, None

    start_idx = 1 if skip_first_for_start and len(gps_assignments) > 1 else 0
    start_assignment = gps_assignments[start_idx]
    end_assignment = gps_assignments[-1]

    return _position_record(start_assignment), _position_record(end_assignment)


def _position_record(assignment: FileAssignment) -> dict[str, Any]:
    """Build a position payload from a single GPS-bearing assignment.

    Args:
        assignment: File assignment carrying the selected GPS point and block.

    Returns:
        File name, longitude, latitude, and block fields for the report.

    Raises:
        ValueError: If the assignment has no GPS point."""
    gps_point = assignment.gps_point
    if gps_point is None:
        raise ValueError("position records require a GPS-bearing assignment")
    lon, lat = gps_point
    return {
        "file": assignment.file_name,
        "lon": lon,
        "lat": lat,
        "block": assignment.dominant_block,
    }


# Bounding box for the M3M waypoint-1 zone (between H2 and I blocks, ~100 m buffer).
# H2: lon [-122.8984, -122.8972] lat [38.4556, 38.4571]
# I:  lon [-122.9007, -122.8981] lat [38.4538, 38.4559]
# (min_lon, max_lon, min_lat, max_lat)
_M3M_WAYPOINT1_ZONE = (-122.902, -122.896, 38.452, 38.458)


def _is_in_m3m_waypoint1_zone(lon: float, lat: float) -> bool:
    """Return True when a GPS point falls within the M3M waypoint-1 zone.

    The zone covers the area between and around the H2 and I blocks where the drone is expected
    to capture a photo at waypoint 1 before each M3M survey flight.

    Args:
        lon: Longitude.
        lat: Latitude.

    Returns:
        True when the point falls within the waypoint-1 zone.
    """
    min_lon, max_lon, min_lat, max_lat = _M3M_WAYPOINT1_ZONE
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def _build_m3m_waypoint_1_record(
    waypoint_1_point: tuple[float, float] | None,
) -> dict[str, bool | None]:
    """Build the structured waypoint-1 payload for an M3M folder set.

    Args:
        waypoint_1_point: First-file GPS point, or ``None`` when no waypoint GPS is available.

    Returns:
        A report payload describing whether waypoint GPS exists and whether it is in-zone.
    """
    if waypoint_1_point is None:
        return {"has_gps": False, "in_zone": None}

    lon, lat = waypoint_1_point
    return {"has_gps": True, "in_zone": _is_in_m3m_waypoint1_zone(lon, lat)}


def _waypoint_1_is_in_zone(record: dict[str, Any]) -> bool:
    """Return True when a set report record has an in-zone waypoint-1 payload.

    Args:
        record: Structured set report payload.

    Returns:
        True when waypoint-1 GPS exists and falls in the expected zone.
    """
    waypoint_1 = record.get("waypoint_1")
    return (
        isinstance(waypoint_1, dict)
        and bool(waypoint_1.get("has_gps"))
        and bool(waypoint_1.get("in_zone"))
    )


__all__ = ["build_set_report_record"]
