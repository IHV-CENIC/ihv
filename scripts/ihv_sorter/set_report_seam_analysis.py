"""Measure timestamp and GPS evidence around sorter report seams."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path

from scripts.geographic_distance import haversine_distance as _haversine_distance
from scripts.ihv_sorter.models import FileAssignment


_IndexedMeasure = tuple[int, float]
_AssignmentPair = tuple[int, FileAssignment, FileAssignment]


def locate_seam_boundary(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
    *,
    media_files: list[Path] | None,
) -> dict[str, str | float]:
    """Locate the strongest timestamp and GPS evidence around a candidate seam.

    Timestamp and GPS evidence are measured independently, so they may identify different
    consecutive file pairs when unknown assignments separate the known block regions.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: Zero-based index of the last file in the before-block run.
        to_idx: Zero-based index of the first file in the after-block run.
        media_files: Optional local media paths used for timestamp-gap analysis.

    Returns:
        Available timestamp and GPS seam fields. A zero-width span or missing evidence produces
        an empty payload.
    """

    timestamp_seam = _largest_timestamp_gap(
        assignments,
        from_idx,
        to_idx,
        media_files=media_files,
    )
    gps_seam = _largest_gps_distance(assignments, from_idx, to_idx)
    return {
        **_timestamp_seam_payload(assignments, timestamp_seam),
        **_gps_seam_payload(assignments, gps_seam),
    }


def _assignment_pairs(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
) -> Iterator[_AssignmentPair]:
    """Yield indexed consecutive assignments inside an inclusive seam span.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: First assignment index in the span.
        to_idx: Final assignment index in the span.

    Yields:
        Index and assignments immediately before and after each candidate boundary.
    """

    for index in range(from_idx, to_idx):
        yield index, assignments[index], assignments[index + 1]


def _largest_timestamp_gap(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
    *,
    media_files: list[Path] | None,
) -> _IndexedMeasure | None:
    """Return the indexed largest readable modification-time gap.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: First assignment index in the span.
        to_idx: Final assignment index in the span.
        media_files: Optional local files keyed to assignments by basename.

    Returns:
        Pair index and gap seconds, or ``None`` when timestamp evidence is unavailable.
    """

    by_name = {file_path.name: file_path for file_path in media_files or []}
    if not by_name:
        return None
    candidates: list[_IndexedMeasure] = []
    for index, assignment_a, assignment_b in _assignment_pairs(
        assignments,
        from_idx,
        to_idx,
    ):
        gap_seconds = _timestamp_gap_seconds(assignment_a, assignment_b, by_name=by_name)
        if gap_seconds is not None:
            candidates.append((index, gap_seconds))
    return _largest_measure(candidates)


def _timestamp_gap_seconds(
    assignment_a: FileAssignment,
    assignment_b: FileAssignment,
    *,
    by_name: dict[str, Path],
) -> float | None:
    """Measure one assignment pair's timestamp gap when both files are readable.

    Args:
        assignment_a: Assignment immediately before the candidate boundary.
        assignment_b: Assignment immediately after the candidate boundary.
        by_name: Local media paths keyed by basename.

    Returns:
        Absolute modification-time gap in seconds, or ``None`` when either file is absent or
        cannot be inspected.
    """

    path_a = by_name.get(assignment_a.file_name)
    path_b = by_name.get(assignment_b.file_name)
    if path_a is None or path_b is None:
        return None
    try:
        return abs(path_b.stat().st_mtime - path_a.stat().st_mtime)
    except OSError:
        return None


def _largest_gps_distance(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
) -> _IndexedMeasure | None:
    """Return the indexed largest GPS distance across the candidate span.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: First assignment index in the span.
        to_idx: Final assignment index in the span.

    Returns:
        Pair index and distance meters, or ``None`` when no consecutive pair has two GPS
        points.
    """

    candidates: list[_IndexedMeasure] = []
    for index, assignment_a, assignment_b in _assignment_pairs(
        assignments,
        from_idx,
        to_idx,
    ):
        if assignment_a.gps_point is None or assignment_b.gps_point is None:
            continue
        lon_a, lat_a = assignment_a.gps_point
        lon_b, lat_b = assignment_b.gps_point
        candidates.append(
            (
                index,
                _haversine_distance(
                    lat_a,
                    lon_a,
                    lat_b,
                    lon_b,
                    unit="m",
                ),
            )
        )
    return _largest_measure(candidates)


def _largest_measure(
    candidates: Iterable[_IndexedMeasure],
) -> _IndexedMeasure | None:
    """Return the first indexed measure with the largest value.

    Args:
        candidates: Indexed non-negative measurements in source order.

    Returns:
        Largest candidate, retaining the first candidate on ties, or ``None`` when empty.
    """

    return max(candidates, key=lambda candidate: candidate[1], default=None)


def _timestamp_seam_payload(
    assignments: list[FileAssignment],
    seam: _IndexedMeasure | None,
) -> dict[str, str | float]:
    """Serialize timestamp evidence for one strongest indexed pair."""

    if seam is None:
        return {}
    index, gap_seconds = seam
    return {
        "timestamp_seam_before": assignments[index].file_name,
        "timestamp_seam_after": assignments[index + 1].file_name,
        "timestamp_gap_s": round(gap_seconds, 1),
    }


def _gps_seam_payload(
    assignments: list[FileAssignment],
    seam: _IndexedMeasure | None,
) -> dict[str, str | float]:
    """Serialize GPS evidence for one strongest indexed pair."""

    if seam is None:
        return {}
    index, distance_meters = seam
    return {
        "gps_seam_before": assignments[index].file_name,
        "gps_seam_after": assignments[index + 1].file_name,
        "gps_distance_m": round(distance_meters, 1),
    }


__all__ = ["locate_seam_boundary"]
