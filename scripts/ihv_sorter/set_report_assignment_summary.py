"""Assignment summary helpers for sorter set report records."""

from __future__ import annotations

from collections.abc import Sequence

from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.models import FileAssignment


def build_assignment_stats(assignments: Sequence[FileAssignment]) -> dict[str, int]:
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
        1 for assignment in assignments if assignment.dominant_block == UNKNOWN_BLOCK
    )
    return {
        "direct_assignments": direct_assignments,
        "inferred_assignments": inferred_assignments,
        "unknown_assignments": unknown_assignments,
    }


def collect_gps_warnings(assignments: Sequence[FileAssignment]) -> list[str]:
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


__all__ = [
    "build_assignment_stats",
    "collect_gps_warnings",
]
