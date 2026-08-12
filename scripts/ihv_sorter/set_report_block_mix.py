"""Block-mix summarization helpers for sorter set reports.

Only block-mix decisions are public here; nearest-block display helpers remain private to their
canonical owner.
"""

from __future__ import annotations

from collections import Counter

import scripts.ihv_sorter.set_report_nearest as _set_report_nearest
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK, ranked_block_counts
from scripts.ihv_sorter.models import FileAssignment, MediaSet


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


def has_gps_evidence(assignments: list[FileAssignment]) -> bool:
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


def nearest_unknown_tag(assignments: list[FileAssignment]) -> str | None:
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


def summarize_block_mix(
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
        return UNKNOWN_BLOCK, UNKNOWN_BLOCK, "No assignments were produced"

    if not has_gps_evidence(assignments):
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
    nearest_tag = nearest_unknown_tag(assignments)
    parts: list[str] = []
    for block, value in ranked_block_counts(counts):
        display_block = nearest_tag if block == UNKNOWN_BLOCK and nearest_tag else block
        percentage = int(round((value / total) * 100))
        parts.append(f"{display_block} ({value}/{total}, {percentage}%)")
    return primary_block, ", ".join(parts), routing_note


__all__ = [
    "choose_primary_block",
    "has_gps_evidence",
    "nearest_unknown_tag",
    "summarize_block_mix",
]
