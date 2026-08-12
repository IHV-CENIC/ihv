"""Nearest-block review helpers for sorter set reports."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.models import FileAssignment


def format_nearest_block_tag(block: str, dist_m: float) -> str:
    """Format a nearest-block review tag for GPS points outside polygons.

    Args:
        block: Closest known block label.
        dist_m: Distance to the block in meters.

    Returns:
        A compact display tag such as ``"I (4m)"``.
    """
    return f"{block} ({round(dist_m)}m)"


def nearest_assignment_block(
    assignments: Iterable[FileAssignment],
) -> tuple[str, float] | None:
    """Return the nearest block and distance across assignment metadata.

    Args:
        assignments: File assignments that may carry nearest-block metadata.

    Returns:
        The closest ``(block, distance_m)`` pair, or ``None`` when no assignment
        carries nearest-block evidence.
    """
    best: tuple[str, float] | None = None
    for assignment in assignments:
        if assignment.nearest_block is None or assignment.nearest_block_dist_m is None:
            continue
        if best is None or assignment.nearest_block_dist_m < best[1]:
            best = (assignment.nearest_block, assignment.nearest_block_dist_m)
    return best


def nearest_block_display_payload(
    nearest_block: tuple[str, float],
    *,
    include_display: bool = True,
) -> dict[str, Any]:
    """Build report fields for a nearest-block review tag.

    Args:
        nearest_block: Closest block label and distance in meters.
        include_display: Whether to include the human-readable ``block_display`` tag.

    Returns:
        Report fields carrying rounded distance and optional display text.
    """
    block, dist_m = nearest_block
    payload: dict[str, Any] = {
        "nearest_block": block,
        "nearest_block_dist_m": round(dist_m),
    }
    if include_display:
        payload["block_display"] = format_nearest_block_tag(block, dist_m)
    return payload


def nearest_unknown_block_record(
    assignments: list[FileAssignment],
) -> dict[str, Any] | None:
    """Return the nearest-block payload for unknown assignments, if any.

    Args:
        assignments: File assignments for one set report.

    Returns:
        A rounded nearest-block review payload, or ``None`` when no unknown GPS assignment has
        nearest-block evidence.
    """
    nearest_unknown = nearest_assignment_block(
        assignment
        for assignment in assignments
        if (
            assignment.dominant_block == UNKNOWN_BLOCK
            and assignment.point_count > 0
            and assignment.nearest_block is not None
            and assignment.nearest_block_dist_m is not None
        )
    )

    if nearest_unknown is None:
        return None
    return {"block": nearest_unknown[0], "dist_m": round(nearest_unknown[1])}


__all__ = [
    "format_nearest_block_tag",
    "nearest_assignment_block",
    "nearest_block_display_payload",
    "nearest_unknown_block_record",
]
