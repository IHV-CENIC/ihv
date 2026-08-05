"""Start and end position helpers for sorter set reports."""

from __future__ import annotations

from typing import Any

from scripts.ihv_sorter.models import FileAssignment


def build_set_position_records(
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
    """Build a position payload from a single GPS-bearing assignment."""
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


__all__ = ["build_set_position_records"]
