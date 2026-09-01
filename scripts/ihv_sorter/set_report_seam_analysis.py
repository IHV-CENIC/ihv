"""Measure timestamp and GPS evidence around sorter report seams.

Both evidence kinds use one typed strongest-pair selection and payload projection while
retaining independent measurements, winning pairs, and report field names.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from scripts.geographic_distance import haversine_distance as _haversine_distance
from scripts.ihv_sorter.models import FileAssignment


_AssignmentPair = tuple[int, FileAssignment, FileAssignment]
_PairMeasure = Callable[[FileAssignment, FileAssignment], float | None]


@dataclass(frozen=True)
class _SeamEvidenceSpec:
    """Describe one independently selected seam-evidence projection.

    Attributes:
        before_field: Report field for the assignment before the strongest pair.
        after_field: Report field for the assignment after the strongest pair.
        value_field: Report field for the rounded pair measurement.
        measure_pair: Evidence-specific consecutive-assignment measurement.
    """

    before_field: str
    after_field: str
    value_field: str
    measure_pair: _PairMeasure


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

    media_paths_by_name = {file_path.name: file_path for file_path in media_files or []}
    timestamp_spec = _SeamEvidenceSpec(
        before_field="timestamp_seam_before",
        after_field="timestamp_seam_after",
        value_field="timestamp_gap_s",
        measure_pair=partial(
            _timestamp_gap_seconds,
            paths_by_name=media_paths_by_name,
        ),
    )
    gps_spec = _SeamEvidenceSpec(
        before_field="gps_seam_before",
        after_field="gps_seam_after",
        value_field="gps_distance_m",
        measure_pair=_gps_distance_meters,
    )
    return {
        **_strongest_seam_payload(
            assignments,
            from_idx,
            to_idx,
            spec=timestamp_spec,
        ),
        **_strongest_seam_payload(
            assignments,
            from_idx,
            to_idx,
            spec=gps_spec,
        ),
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


def _timestamp_gap_seconds(
    assignment_a: FileAssignment,
    assignment_b: FileAssignment,
    *,
    paths_by_name: dict[str, Path],
) -> float | None:
    """Measure one assignment pair's timestamp gap when both files are readable.

    Args:
        assignment_a: Assignment immediately before the candidate boundary.
        assignment_b: Assignment immediately after the candidate boundary.
        paths_by_name: Local media paths keyed by basename.

    Returns:
        Absolute modification-time gap in seconds, or ``None`` when either file is absent or
        cannot be inspected.
    """

    path_a = paths_by_name.get(assignment_a.file_name)
    path_b = paths_by_name.get(assignment_b.file_name)
    if path_a is None or path_b is None:
        return None
    try:
        return abs(path_b.stat().st_mtime - path_a.stat().st_mtime)
    except OSError:
        return None


def _gps_distance_meters(
    assignment_a: FileAssignment,
    assignment_b: FileAssignment,
) -> float | None:
    """Measure one assignment pair's GPS distance when both points exist.

    Args:
        assignment_a: Assignment immediately before the candidate boundary.
        assignment_b: Assignment immediately after the candidate boundary.

    Returns:
        Haversine distance in metres, or ``None`` when either assignment lacks a GPS point.
    """

    if assignment_a.gps_point is None or assignment_b.gps_point is None:
        return None
    lon_a, lat_a = assignment_a.gps_point
    lon_b, lat_b = assignment_b.gps_point
    return _haversine_distance(
        lat_a,
        lon_a,
        lat_b,
        lon_b,
        unit="m",
    )


def _strongest_seam_payload(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
    *,
    spec: _SeamEvidenceSpec,
) -> dict[str, str | float]:
    """Select and serialize one evidence kind's strongest consecutive pair.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: First assignment index in the candidate span.
        to_idx: Final assignment index in the candidate span.
        spec: Evidence-specific measurement and report-field contract.

    Returns:
        Before/after filenames and rounded value for the first largest measurement, or an empty
        payload when no pair produces evidence.
    """

    candidates = (
        (index, value)
        for index, assignment_a, assignment_b in _assignment_pairs(
            assignments,
            from_idx,
            to_idx,
        )
        if (value := spec.measure_pair(assignment_a, assignment_b)) is not None
    )
    strongest = max(candidates, key=lambda candidate: candidate[1], default=None)
    if strongest is None:
        return {}
    index, value = strongest
    return {
        spec.before_field: assignments[index].file_name,
        spec.after_field: assignments[index + 1].file_name,
        spec.value_field: round(value, 1),
    }


__all__ = ["locate_seam_boundary"]
