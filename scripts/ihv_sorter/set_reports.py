"""Per-set routing and record helpers for the unsorted-media sorter.

The helpers in this module compress per-file assignments into report-friendly ranges and build
the structured per-set payloads used by the sorter reports.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from ihv_sorter.kml_blocks import UNKNOWN_BLOCK, ranked_block_counts
from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_report_records import (
    build_base_set_report_record,
    build_destination_path,
    build_filename_chunk_records,
    build_set_created_record,
    build_set_position_records,
    build_video_point_chunk_records,
    format_nearest_block_tag,
    nearest_unknown_block_record,
)
from ihv_sorter.set_report_ranges import (
    build_folder_gps_seam_summary,
)
from ihv_sorter.set_date_resolution import SetDateInfo

# Bounding box for the M3M waypoint-1 zone (between H2 and I blocks, ~100 m buffer).
# H2: lon [-122.8984, -122.8972] lat [38.4556, 38.4571]
# I:  lon [-122.9007, -122.8981] lat [38.4538, 38.4559]
# (min_lon, max_lon, min_lat, max_lat)
M3M_WAYPOINT1_ZONE = (-122.902, -122.896, 38.452, 38.458)


def is_in_m3m_waypoint1_zone(lon: float, lat: float) -> bool:
    """Return True if the GPS point falls within the M3M waypoint-1 zone.

    The zone covers the area between and around the H2 and I blocks where the
    drone is expected to capture a photo at waypoint 1 before each M3M survey
    flight.

    Args:
        lon: Longitude.
        lat: Latitude.

    Returns:
        True if the point falls within the waypoint-1 zone.
    """
    min_lon, max_lon, min_lat, max_lat = M3M_WAYPOINT1_ZONE
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def choose_primary_block(counts: Counter[str]) -> tuple[str, str | None]:
    """Choose the primary block for a set and optional routing note.

    Args:
        counts: Assignment counts keyed by block name.

    Returns:
        A tuple of primary block label and optional routing note.
    """
    if not counts:
        return UNKNOWN_BLOCK, "No GPS hits found"

    known_ranked = ranked_block_counts(counts, excluded_blocks=frozenset({UNKNOWN_BLOCK}))
    if not known_ranked:
        return UNKNOWN_BLOCK, "GPS points found outside block polygons"

    top_block, top_count = known_ranked[0]
    unknown_count = counts.get(UNKNOWN_BLOCK, 0)
    tied_blocks = [block for block, value in known_ranked if value == top_count]
    if unknown_count >= top_count and unknown_count > 0:
        return (
            UNKNOWN_BLOCK,
            f"{UNKNOWN_BLOCK} hits are at least as common as the strongest known block",
        )
    if len(tied_blocks) > 1:
        return UNKNOWN_BLOCK, f"Tied top block counts: {', '.join(tied_blocks)}"
    return top_block, None


def _has_gps_evidence(assignments: list[FileAssignment]) -> bool:
    """Return True when assignments contain parsed or embedded GPS points."""
    return any(
        assignment.point_count > 0
        or assignment.gps_point is not None
        or bool(assignment.point_blocks)
        for assignment in assignments
    )


def _nearest_unknown_tag(assignments: list[FileAssignment]) -> str | None:
    """Return the closest-block tag for outside-polygon GPS assignments."""
    nearest = nearest_unknown_block_record(assignments)
    if nearest is None:
        return None
    block = nearest.get("block")
    dist_m = nearest.get("dist_m")
    if block is None or dist_m is None:
        return None
    try:
        return format_nearest_block_tag(str(block), float(dist_m))
    except (TypeError, ValueError):
        return None


def summarize_block_mix(
    media_set: MediaSet,
    assignments: list[FileAssignment],
) -> tuple[str, str, str | None]:
    """Summarize the block mix for a set of assignments.

    Args:
        media_set: Media set being summarized.
        assignments: File assignments for the set.

    Returns:
        The primary block, display mix, and optional routing note.
    """

    if not assignments:
        return UNKNOWN_BLOCK, UNKNOWN_BLOCK, "No assignments were produced"

    if not _has_gps_evidence(assignments):
        return UNKNOWN_BLOCK, UNKNOWN_BLOCK, "No GPS hits found"

    counts: Counter[str] = Counter()
    total = 0

    if media_set.mode == "i360-video-set":
        for label in assignments[0].point_blocks:
            counts[label] += 1
            total += 1
    else:
        for assignment in assignments:
            counts[assignment.dominant_block] += 1
            total += 1

    if total <= 0:
        return UNKNOWN_BLOCK, UNKNOWN_BLOCK, "No GPS hits found"

    primary_block, routing_note = choose_primary_block(counts)
    nearest_unknown_tag = _nearest_unknown_tag(assignments)
    parts: list[str] = []
    for block, value in ranked_block_counts(counts):
        display_block = (
            nearest_unknown_tag
            if block == UNKNOWN_BLOCK and nearest_unknown_tag
            else block
        )
        percentage = int(round((value / total) * 100))
        parts.append(f"{display_block} ({value}/{total}, {percentage}%)")
    return primary_block, ", ".join(parts), routing_note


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
    primary_block, block_mix, routing_note = summarize_block_mix(media_set, assignments)
    gps_seam = None
    if media_set.mode == "folder-set":
        gps_seam = build_folder_gps_seam_summary(
            assignments,
            block_order,
            media_set.media_files,
        )

    direct_assignments = sum(
        1 for assignment in assignments if not assignment.derived_from_file
    )
    inferred_assignments = len(assignments) - direct_assignments
    unknown_assignments = sum(
        1 for assignment in assignments if assignment.dominant_block == UNKNOWN_BLOCK
    )
    assignment_stats = {
        "direct_assignments": direct_assignments,
        "inferred_assignments": inferred_assignments,
        "unknown_assignments": unknown_assignments,
    }
    gps_warnings = sorted(
        {
            warning
            for assignment in assignments
            for warning in assignment.gps_warnings
            if warning
        }
    )
    record = build_base_set_report_record(unsorted_root, media_set)
    record.update(
        {
            "assigned_blocks": block_mix,
            "primary_block": primary_block,
            "files_analyzed": len(assignments),
            "set_date": set_date_info.created_date,
            "set_created": build_set_created_record(set_date_info),
            "destination": build_destination_path(
                media_set,
                primary_block,
                set_date_info.created_date,
            ),
            "routing_note": routing_note,
            "gps_seam": gps_seam,
            "filename_chunks": build_filename_chunk_records(
                media_set,
                assignments,
                set_date=set_date_info.created_date,
            ),
            "assignment_stats": assignment_stats,
            "inferred_assignments": inferred_assignments,
            "gps_warnings": gps_warnings,
        }
    )
    record["nearest_unknown_block"] = nearest_unknown_block_record(assignments)

    if media_set.mode == "i360-video-set" and assignments:
        record["video_point_chunks"] = build_video_point_chunk_records(assignments)

    if media_set.source.lower() == "m3m" and media_set.mode == "folder-set":
        if waypoint_1_point is not None:
            lon, lat = waypoint_1_point
            record["waypoint_1"] = {
                "has_gps": True,
                "in_zone": is_in_m3m_waypoint1_zone(lon, lat),
            }
        else:
            record["waypoint_1"] = {"has_gps": False, "in_zone": None}

    waypoint_1_in_zone = (
        isinstance(record.get("waypoint_1"), dict)
        and bool(record["waypoint_1"].get("has_gps"))
        and bool(record["waypoint_1"].get("in_zone"))
    )
    start_position, end_position = build_set_position_records(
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
    record = build_base_set_report_record(unsorted_root, media_set)
    record.update({"status": "failed", "error": str(error)})
    return record
