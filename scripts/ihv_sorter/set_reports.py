"""Per-set routing and record helpers for the unsorted-media sorter.

The helpers in this module compress per-file assignments into report-friendly ranges and build
the structured per-set payloads used by the sorter reports.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path
from typing import Any

from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_report_ranges import (
    build_folder_gps_seam_summary,
    compress_value_ranges,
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


def _chunk_nearest_block(
    assignments: list[FileAssignment],
    start_idx: int,
    end_idx: int,
) -> tuple[str, float] | None:
    """Return the nearest block and distance for a slice of assignments.

    Args:
        assignments: Assignment records covering the full set.
        start_idx: One-based start index for the slice.
        end_idx: One-based inclusive end index for the slice.

    Returns:
        The nearest-block label and distance in meters for the slice, or ``None`` when the
        slice contains no nearest-block metadata.
    """
    best: tuple[str, float] | None = None
    for assignment in assignments[start_idx - 1:end_idx]:
        if assignment.nearest_block is None or assignment.nearest_block_dist_m is None:
            continue
        if best is None or assignment.nearest_block_dist_m < best[1]:
            best = (assignment.nearest_block, assignment.nearest_block_dist_m)
    return best


def choose_primary_block(counts: Counter[str]) -> tuple[str, str | None]:
    """Choose the primary block for a set and optional routing note.

    Args:
        counts: Assignment counts keyed by block name.

    Returns:
        A tuple of primary block label and optional routing note.
    """
    if not counts:
        return "UNKNOWN", "No GPS hits found"

    known_ranked = sorted(
        ((block, value) for block, value in counts.items() if block != "UNKNOWN"),
        key=lambda kv: (-kv[1], kv[0]),
    )
    if not known_ranked:
        return "UNKNOWN", "No known block hits found"

    top_block, top_count = known_ranked[0]
    unknown_count = counts.get("UNKNOWN", 0)
    tied_blocks = [block for block, value in known_ranked if value == top_count]
    if unknown_count >= top_count and unknown_count > 0:
        return "UNKNOWN", "UNKNOWN hits are at least as common as the strongest known block"
    if len(tied_blocks) > 1:
        return "UNKNOWN", f"Tied top block counts: {', '.join(tied_blocks)}"
    return top_block, None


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
        return "UNKNOWN", "UNKNOWN", "No assignments were produced"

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
        return "UNKNOWN", "UNKNOWN", "No GPS hits found"

    primary_block, routing_note = choose_primary_block(counts)
    display_items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    parts = [
        f"{block} ({value}/{total}, {int(round((value / total) * 100))}%)"
        for block, value in display_items
    ]
    return primary_block, ", ".join(parts), routing_note


def build_destination_path(
    media_set: MediaSet,
    block_label: str,
    set_date: str,
    *,
    file_name: str | None = None,
) -> str:
    """Build the destination path for a set or chunk.

    Args:
        media_set: Media set being reported.
        block_label: Block label to place in the destination path.
        set_date: Resolved set date.
        file_name: Optional leaf file name for chunk destinations.

    Returns:
        The destination path under ``IHV_BLOCKS``.
    """
    source = media_set.source.upper()
    block = block_label if block_label else "UNKNOWN"
    if media_set.mode == "folder-set":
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
        assignments: File assignments for the set.
        set_date: Resolved set date.

    Returns:
        A list of filename-chunk record mappings.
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
        if block == "UNKNOWN":
            nb = _chunk_nearest_block(assignments, start_idx, end_idx)
            if nb is not None:
                chunk["nearest_block"] = nb[0]
                chunk["nearest_block_dist_m"] = round(nb[1])
        records.append(chunk)
    return records


def build_video_point_chunk_records(assignments: list[FileAssignment]) -> list[dict[str, Any]]:
    """Build video-point chunk records for a set report.

    Args:
        assignments: File assignments for the set.

    Returns:
        A list of video-point chunk record mappings.
    """
    if not assignments:
        return []

    return [
        {
            "start": start_idx,
            "end": end_idx,
            "block": block,
            "count": count,
        }
        for start_idx, end_idx, block, count in compress_value_ranges(
            assignments[0].point_blocks,
            get_value=lambda label: label,
        )
    ]


def build_set_position_records(
    assignments: list[FileAssignment],
    *,
    skip_first_for_start: bool = False,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return start and end position records from the GPS-bearing assignments.

    Scans ``assignments`` for entries with a ``gps_point`` and returns the
    first (start) and last (end) as structured dicts.  When
    ``skip_first_for_start`` is ``True`` and more than one GPS-bearing
    assignment exists the first GPS entry is skipped for the start position
    (used to step past the M3M waypoint-1 shot).

    Args:
        assignments: File assignments for the set.
        skip_first_for_start: Skip the first GPS-bearing assignment when
            determining the start position.

    Returns:
        A ``(start_position, end_position)`` tuple.  Either element is
        ``None`` when no suitable GPS-bearing assignment was found.
    """
    gps_assignments = [a for a in assignments if a.gps_point is not None]
    if not gps_assignments:
        return None, None

    start_idx = 1 if skip_first_for_start and len(gps_assignments) > 1 else 0
    start_a = gps_assignments[start_idx]
    end_a = gps_assignments[-1]

    def _pos(assignment: FileAssignment) -> dict[str, Any]:
        lon, lat = assignment.gps_point
        return {
            "file": assignment.file_name,
            "lon": lon,
            "lat": lat,
            "block": assignment.dominant_block,
        }

    return _pos(start_a), _pos(end_a)


def _empty_set_created_record() -> dict[str, Any]:
    """Build the default nested ``set_created`` payload for set report records.

    Returns:
        Default field mapping used before set-date resolution populates the nested payload.
    """
    return {
        "date": "",
        "resolved_via": "",
        "metadata_date": "",
        "metadata_source": "",
        "metadata_file": "",
        "filename_date": "",
        "filename_source": "",
        "filename_file": "",
        "last_modified_date": "",
        "last_modified_source": "",
        "last_modified_file": "",
        "discrepancy_note": "",
    }


def _build_base_set_report_record(unsorted_root: Path, media_set: MediaSet) -> dict[str, Any]:
    """Build the shared default shape for success and failure set reports.

    Args:
        unsorted_root: Root directory used to compute the relative set path.
        media_set: Media set being converted into a report record.

    Returns:
        Default report payload populated with stable set metadata and empty placeholder fields.
    """
    set_rel = media_set.set_path.relative_to(unsorted_root).as_posix()
    return {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "assigned_blocks": "UNKNOWN",
        "primary_block": "UNKNOWN",
        "files_analyzed": 0,
        "set_date": "",
        "set_created": _empty_set_created_record(),
        "destination": "",
        "routing_note": "",
        "gps_seam": None,
        "filename_chunks": [],
        "assignment_stats": {
            "direct_assignments": 0,
            "inferred_assignments": 0,
            "unknown_assignments": 0,
        },
        "inferred_assignments": 0,
        "nearest_unknown_block": None,
    }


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

    direct_assignments = sum(1 for assignment in assignments if not assignment.inferred_from)
    inferred_assignments = len(assignments) - direct_assignments
    unknown_assignments = sum(
        1 for assignment in assignments if assignment.dominant_block == "UNKNOWN"
    )
    assignment_stats = {
        "direct_assignments": direct_assignments,
        "inferred_assignments": inferred_assignments,
        "unknown_assignments": unknown_assignments,
    }
    record = _build_base_set_report_record(unsorted_root, media_set)
    record.update(
        {
            "assigned_blocks": block_mix,
            "primary_block": primary_block,
            "files_analyzed": len(assignments),
            "set_date": set_date_info.created_date,
            "set_created": {
                "date": set_date_info.created_date,
                "resolved_via": set_date_info.resolved_via,
                "metadata_date": set_date_info.metadata_date,
                "metadata_source": set_date_info.metadata_source,
                "metadata_file": set_date_info.metadata_file,
                "filename_date": set_date_info.filename_date,
                "filename_source": set_date_info.filename_source,
                "filename_file": set_date_info.filename_file,
                "last_modified_date": set_date_info.last_modified_date,
                "last_modified_source": set_date_info.last_modified_source,
                "last_modified_file": set_date_info.last_modified_file,
                "discrepancy_note": set_date_info.discrepancy_note,
            },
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
        }
    )

    unknown_nearest: tuple[str, float] | None = None
    for assignment in assignments:
        if (
            assignment.dominant_block == "UNKNOWN"
            and assignment.nearest_block is not None
            and assignment.nearest_block_dist_m is not None
        ):
            if unknown_nearest is None or assignment.nearest_block_dist_m < unknown_nearest[1]:
                unknown_nearest = (assignment.nearest_block, assignment.nearest_block_dist_m)
    record["nearest_unknown_block"] = (
        {"block": unknown_nearest[0], "dist_m": round(unknown_nearest[1])}
        if unknown_nearest is not None
        else None
    )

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
    record = _build_base_set_report_record(unsorted_root, media_set)
    record.update({"status": "failed", "error": str(error)})
    return record
