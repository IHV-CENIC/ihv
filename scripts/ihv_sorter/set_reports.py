"""Per-set routing and record helpers for the unsorted-media sorter.

The helpers in this module compress per-file assignments into report-friendly ranges and build
the structured per-set payloads used by the sorter reports.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Sequence, TypeVar

from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_date_resolution import SetDateInfo

ItemT = TypeVar("ItemT")
ValueT = TypeVar("ValueT")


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


def compress_file_ranges(assignments: list[FileAssignment]) -> list[tuple[str, str, str, int]]:
    """Compress file assignments into filename ranges.

    Args:
        assignments: File assignments to compress.

    Returns:
        Ranges expressed by start file name, end file name, block, and count.
    """
    return [
        (
            assignments[start_idx - 1].file_name,
            assignments[end_idx - 1].file_name,
            block,
            count,
        )
        for start_idx, end_idx, block, count in compress_value_ranges(
            assignments,
            get_value=lambda assignment: assignment.dominant_block,
        )
    ]


def compress_label_ranges(labels: list[str]) -> list[tuple[int, int, str, int]]:
    """Compress repeated labels into range tuples.

    Args:
        labels: Ordered labels to compress.

    Returns:
        A list of ``(start_idx, end_idx, label, count)`` tuples.
    """
    return compress_value_ranges(labels, get_value=lambda label: label)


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


def build_folder_gps_seam_summary(
    assignments: list[FileAssignment],
    block_order: dict[str, int] | None,
) -> dict[str, Any] | None:
    """Return seam metadata when a folder spans non-adjacent GPS blocks.

    Args:
        assignments: File assignments for the folder set.
        block_order: Optional block ordering map.

    Returns:
        A seam summary payload or ``None`` when no seam is detected.
    """

    if block_order is None or not assignments:
        return None

    chunks = [chunk for chunk in compress_file_ranges(assignments) if chunk[2] != "UNKNOWN"]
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
        after_start, after_end, _, after_count = chunks[index]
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
        }

    return None


def build_assignment_stats(assignments: list[FileAssignment]) -> dict[str, int]:
    """Build simple assignment statistics for a set.

    Args:
        assignments: File assignments for the set.

    Returns:
        Counts of direct, inferred, and unknown assignments.
    """
    direct_assignments = sum(1 for assignment in assignments if not assignment.inferred_from)
    inferred_assignments = len(assignments) - direct_assignments
    unknown_assignments = sum(
        1 for assignment in assignments if assignment.dominant_block == "UNKNOWN"
    )
    return {
        "direct_assignments": direct_assignments,
        "inferred_assignments": inferred_assignments,
        "unknown_assignments": unknown_assignments,
    }


def build_set_created_payload(set_date_info: SetDateInfo) -> dict[str, str | None]:
    """Convert set-date resolution details into a serializable payload.

    Args:
        set_date_info: Resolved set-date information.

    Returns:
        A JSON-serializable payload with provenance fields.
    """
    return {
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
    }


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


def destination_for_set(media_set: MediaSet, block_label: str, set_date: str) -> str:
    """Build the destination path for a whole set."""
    return build_destination_path(media_set, block_label, set_date)


def destination_for_chunk(
    media_set: MediaSet,
    block: str,
    set_date: str,
    file_name: str,
) -> str:
    """Build the destination path for one chunk file."""
    return build_destination_path(media_set, block, set_date, file_name=file_name)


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
    return [
        {
            "start": start,
            "end": end,
            "block": block,
            "count": count,
            "destination": destination_for_chunk(
                media_set,
                block,
                set_date,
                start,
            ),
        }
        for start, end, block, count in compress_file_ranges(assignments)
    ]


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
        for start_idx, end_idx, block, count in compress_label_ranges(
            assignments[0].point_blocks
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
        gps_seam = build_folder_gps_seam_summary(assignments, block_order)

    assignment_stats = build_assignment_stats(assignments)
    record: dict[str, Any] = {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "assigned_blocks": block_mix,
        "primary_block": primary_block,
        "files_analyzed": len(assignments),
        "set_date": set_date_info.created_date,
        "set_created": build_set_created_payload(set_date_info),
        "destination": destination_for_set(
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
        "inferred_assignments": assignment_stats["inferred_assignments"],
    }

    if media_set.mode == "i360-video-set" and assignments:
        record["video_point_chunks"] = build_video_point_chunk_records(assignments)

    return record
