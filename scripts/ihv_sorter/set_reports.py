"""Per-set routing and record helpers for the unsorted-media sorter.

The helpers in this module compress per-file assignments into report-friendly ranges and build
the structured per-set payloads used by the sorter reports.
"""

from __future__ import annotations

import datetime as dt
import math
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Sequence, TypeVar

from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_date_resolution import SetDateInfo

ItemT = TypeVar("ItemT")
ValueT = TypeVar("ValueT")


def _chunk_nearest_block(
    assignments: list[FileAssignment],
    start_idx: int,
    end_idx: int,
) -> tuple[str, float] | None:
    """Return the nearest block and distance for a slice of assignments (1-based indices)."""
    best: tuple[str, float] | None = None
    for assignment in assignments[start_idx - 1:end_idx]:
        if assignment.nearest_block is None or assignment.nearest_block_dist_m is None:
            continue
        if best is None or assignment.nearest_block_dist_m < best[1]:
            best = (assignment.nearest_block, assignment.nearest_block_dist_m)
    return best


def compress_value_ranges(
    items: Sequence[ItemT],
    *,
    get_value: Callable[[ItemT], ValueT],
) -> list[tuple[int, int, ValueT, int]]:
    """Compress adjacent items with equal values into range tuples.

    Args:
        items: Ordered items to compress.
        get_value: Callback that extracts the value used for grouping.

    Returns:
        A list of ``(start_idx, end_idx, value, count)`` tuples.
    """
    ranges: list[tuple[int, int, ValueT, int]] = []
    if not items:
        return ranges

    start_idx = 1
    end_idx = 1
    current = get_value(items[0])
    count = 1

    for idx, item in enumerate(items[1:], start=2):
        value = get_value(item)
        if value == current:
            end_idx = idx
            count += 1
            continue
        ranges.append((start_idx, end_idx, current, count))
        start_idx = idx
        end_idx = idx
        current = value
        count = 1

    ranges.append((start_idx, end_idx, current, count))
    return ranges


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


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in metres between two (lon, lat) points.

    Args:
        lon1: Longitude of the first point in decimal degrees.
        lat1: Latitude of the first point in decimal degrees.
        lon2: Longitude of the second point in decimal degrees.
        lat2: Latitude of the second point in decimal degrees.

    Returns:
        Distance in metres.
    """
    R = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    )
    return R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _locate_seam_boundary(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
    *,
    media_files: list[Path] | None,
) -> dict[str, Any]:
    """Scan the boundary range to pinpoint the exact seam location.

    Checks each consecutive file pair in ``[from_idx, to_idx]`` (0-based,
    inclusive) to find the largest timestamp gap and the largest GPS distance
    jump.  Both metrics are independent: the timestamp seam and GPS seam may
    land at different pairs when UNKNOWN-assigned files sit between the two
    block regions.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: 0-based index of the last file in the before-block run.
        to_idx: 0-based index of the first file in the after-block run.
        media_files: Optional list of local media paths used for mtime lookup.

    Returns:
        A dict with ``timestamp_seam_before``, ``timestamp_seam_after``,
        ``timestamp_gap_s``, ``gps_seam_before``, ``gps_seam_after``, and
        ``gps_distance_m`` keys (each present only when data is available).
    """
    by_name: dict[str, Path] = {}
    if media_files is not None:
        by_name = {f.name: f for f in media_files}

    best_ts: tuple[int, float] | None = None
    best_gps: tuple[int, float] | None = None

    for i in range(from_idx, to_idx):
        asgn_a = assignments[i]
        asgn_b = assignments[i + 1]

        if by_name:
            path_a = by_name.get(asgn_a.file_name)
            path_b = by_name.get(asgn_b.file_name)
            if path_a is not None and path_b is not None:
                try:
                    gap_s = abs(path_b.stat().st_mtime - path_a.stat().st_mtime)
                    if best_ts is None or gap_s > best_ts[1]:
                        best_ts = (i, gap_s)
                except OSError:
                    pass

        if asgn_a.gps_point is not None and asgn_b.gps_point is not None:
            lon_a, lat_a = asgn_a.gps_point
            lon_b, lat_b = asgn_b.gps_point
            dist_m = _haversine_m(lon_a, lat_a, lon_b, lat_b)
            if best_gps is None or dist_m > best_gps[1]:
                best_gps = (i, dist_m)

    result: dict[str, Any] = {}
    if best_ts is not None:
        ts_idx, ts_gap = best_ts
        result["timestamp_seam_before"] = assignments[ts_idx].file_name
        result["timestamp_seam_after"] = assignments[ts_idx + 1].file_name
        result["timestamp_gap_s"] = round(ts_gap, 1)
    if best_gps is not None:
        gps_idx, gps_dist = best_gps
        result["gps_seam_before"] = assignments[gps_idx].file_name
        result["gps_seam_after"] = assignments[gps_idx + 1].file_name
        result["gps_distance_m"] = round(gps_dist, 1)
    return result


def build_folder_gps_seam_summary(
    assignments: list[FileAssignment],
    block_order: dict[str, int] | None,
    media_files: list[Path] | None = None,
) -> dict[str, Any] | None:
    """Return seam metadata when a folder spans non-adjacent GPS blocks.

    Args:
        assignments: File assignments for the folder set.
        block_order: Optional block ordering map.
        media_files: Optional local media paths for timestamp gap analysis.

    Returns:
        A seam summary payload or ``None`` when no seam is detected.
    """

    if block_order is None or not assignments:
        return None

    non_unknown_ranges = [
        (start_idx, end_idx, block, count)
        for start_idx, end_idx, block, count in compress_value_ranges(
            assignments,
            get_value=lambda assignment: assignment.dominant_block,
        )
        if block != "UNKNOWN"
    ]
    chunks = [
        (
            assignments[start_idx - 1].file_name,
            assignments[end_idx - 1].file_name,
            block,
            count,
        )
        for start_idx, end_idx, block, count in non_unknown_ranges
    ]
    if len(chunks) < 2:
        return None

    block_sequence: list[str] = []
    for _, _, block, _ in chunks:
        if not block_sequence or block_sequence[-1] != block:
            block_sequence.append(block)

    if len(set(block_sequence)) < 2:
        return None

    for index, (before_block, after_block) in enumerate(
        zip(block_sequence, block_sequence[1:]),
        start=1,
    ):
        before_index = block_order.get(before_block)
        after_index = block_order.get(after_block)
        if before_index is None or after_index is None:
            continue

        block_gap = abs(after_index - before_index)
        if block_gap <= 1:
            continue

        before_start, before_end, _, before_count = chunks[index - 1]
        before_end_asgn_idx = non_unknown_ranges[index - 1][1] - 1
        after_start, after_end, _, after_count = chunks[index]
        after_start_asgn_idx = non_unknown_ranges[index][0] - 1
        seam_analysis = _locate_seam_boundary(
            assignments,
            before_end_asgn_idx,
            after_start_asgn_idx,
            media_files=media_files,
        )
        return {
            "detected": True,
            "block_sequence": block_sequence,
            "split_ranges": [
                {
                    "start": start,
                    "end": end,
                    "block": block,
                    "count": count,
                }
                for start, end, block, count in chunks
            ],
            "seam_transition": {
                "before_block": before_block,
                "after_block": after_block,
                "before_start": before_start,
                "before_end": before_end,
                "before_count": before_count,
                "after_start": after_start,
                "after_end": after_end,
                "after_count": after_count,
                "block_gap": block_gap,
            },
            "seam_analysis": seam_analysis,
        }

    return None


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


def build_set_report_record(
    unsorted_root: Path,
    media_set: MediaSet,
    assignments: list[FileAssignment],
    set_date_info: SetDateInfo,
    block_order: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build the structured report record for one media set.

    Args:
        unsorted_root: Root directory for unsorted media.
        media_set: Media set being reported.
        assignments: File assignments for the set.
        set_date_info: Resolved set-date information.
        block_order: Optional block ordering map.

    Returns:
        A JSON-serializable report record for the set.
    """
    set_rel = media_set.set_path.relative_to(unsorted_root).as_posix()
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
    record: dict[str, Any] = {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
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

    return record
