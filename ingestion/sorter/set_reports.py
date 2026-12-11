"""Assemble complete successful-set records for the unsorted-media sorter.

Own assignment counts, GPS warnings, M3M launch-marker handling, and set positions.
Block-mix, destination, and chunk projection stay private to complete report construction.
Shared defaults, nearest-block display, and GPS seam analysis retain their owners.
Failed-set placeholders have a separate owner.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import ingestion.sorter.set_report_gps_seam as _set_report_gps_seam
import ingestion.sorter.set_report_nearest as _set_report_nearest
import ingestion.sorter.set_report_records as _set_report_records
from ingestion.spatial.block_hit_summaries import UNKNOWN_BLOCK as _UNKNOWN_BLOCK
from ingestion.sorter.models import FileAssignment, MediaSet
from ingestion.sorter.set_report_ranges import compress_value_ranges
from ingestion.spatial.block_hit_summaries import ranked_block_counts
from ingestion.sorter.set_date_resolution import SetDateInfo


def _choose_primary_block(counts: Counter[str]) -> tuple[str, str | None]:
    """Choose the primary block for a set and optional routing note.

    Args:
        counts: Assignment counts keyed by block name.

    Returns:
        A tuple of primary block label and optional routing note.
    """
    if not counts:
        return _UNKNOWN_BLOCK, "No GPS hits found"

    known_ranked = ranked_block_counts(counts, excluded_blocks=frozenset({_UNKNOWN_BLOCK}))
    if not known_ranked:
        return _UNKNOWN_BLOCK, "GPS points found outside block polygons"

    top_block, top_count = known_ranked[0]
    unknown_count = counts.get(_UNKNOWN_BLOCK, 0)
    tied_blocks = [block for block, value in known_ranked if value == top_count]
    if unknown_count >= top_count and unknown_count > 0:
        return (
            _UNKNOWN_BLOCK,
            f"{_UNKNOWN_BLOCK} hits are at least as common as the strongest known block",
        )
    if len(tied_blocks) > 1:
        return _UNKNOWN_BLOCK, f"Tied top block counts: {', '.join(tied_blocks)}"
    return top_block, None


def _has_gps_evidence(assignments: list[FileAssignment]) -> bool:
    """Return True when assignments contain parsed or embedded GPS points.

    Args:
        assignments: File assignments for one media set.

    Returns:
        True when at least one assignment carries point or block evidence.
    """
    return any(
        assignment.point_count > 0
        or assignment.gps_point is not None
        or bool(assignment.point_blocks)
        for assignment in assignments
    )


def _nearest_unknown_tag(assignments: list[FileAssignment]) -> str | None:
    """Return the closest-block tag for outside-polygon GPS assignments.

    Args:
        assignments: File assignments for one media set.

    Returns:
        A display tag such as ``"I (4m)"``, or ``None`` when no nearest block exists.
    """
    nearest = _set_report_nearest.nearest_unknown_block_record(assignments)
    if nearest is None:
        return None
    block = nearest.get("block")
    dist_m = nearest.get("dist_m")
    if block is None or dist_m is None:
        return None
    try:
        return _set_report_nearest.format_nearest_block_tag(str(block), float(dist_m))
    except (TypeError, ValueError):
        return None


def _summarize_block_mix(
    media_set: MediaSet,
    assignments: list[FileAssignment],
) -> tuple[str, str, str | None]:
    """Summarize the primary block, block mix, and routing note for a set.

    Args:
        media_set: Media set being summarized.
        assignments: File assignments for the set.

    Returns:
        The primary block, display mix, and optional routing note.
    """
    if not assignments:
        return _UNKNOWN_BLOCK, _UNKNOWN_BLOCK, "No assignments were produced"

    if not _has_gps_evidence(assignments):
        return _UNKNOWN_BLOCK, _UNKNOWN_BLOCK, "No GPS hits found"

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
        return _UNKNOWN_BLOCK, _UNKNOWN_BLOCK, "No GPS hits found"

    primary_block, routing_note = _choose_primary_block(counts)
    nearest_tag = _nearest_unknown_tag(assignments)
    parts: list[str] = []
    for block, value in ranked_block_counts(counts):
        display_block = nearest_tag if block == _UNKNOWN_BLOCK and nearest_tag else block
        percentage = int(round((value / total) * 100))
        parts.append(f"{display_block} ({value}/{total}, {percentage}%)")
    return primary_block, ", ".join(parts), routing_note


def _build_destination_path(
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
    block = block_label if block_label else _UNKNOWN_BLOCK
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    elif media_set.mode == "mini-timestamp-set" and file_name is None:
        leaf = media_set.set_path.name
    else:
        leaf = file_name or media_set.media_files[0].name
    return f"IHV_BLOCKS/{block}/{set_date}/{source}/{leaf}"


def _build_filename_chunk_records(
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
            "destination": _build_destination_path(
                media_set,
                block,
                set_date,
                file_name=assignments[start_idx - 1].file_name,
            ),
        }
        if block == _UNKNOWN_BLOCK:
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


def _build_video_point_chunk_records(
    assignments: list[FileAssignment],
) -> list[dict[str, Any]]:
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
        if block == _UNKNOWN_BLOCK and nearest_block is not None:
            record.update(_set_report_nearest.nearest_block_display_payload(nearest_block))
        records.append(record)
    return records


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
    primary_block, block_mix, routing_note = _summarize_block_mix(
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
            "destination": _build_destination_path(
                media_set,
                primary_block,
                set_date_info.created_date,
            ),
            "routing_note": routing_note,
            "gps_seam": gps_seam,
            "filename_chunks": _build_filename_chunk_records(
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
        record["video_point_chunks"] = _build_video_point_chunk_records(assignments)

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
