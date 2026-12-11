"""Build complete folder GPS seam reports from block transitions and local evidence.

Keep boundary indexes, strongest-pair selection, and evidence projection private.
Timestamp and GPS evidence retain independent measurements and winning pairs."""

from __future__ import annotations
from pathlib import Path
from itertools import pairwise
from typing import Any
from ingestion.spatial.block_hit_summaries import UNKNOWN_BLOCK
from ingestion.sorter.models import FileAssignment
from ingestion.sorter.set_report_ranges import compress_value_ranges
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from common.values.geographic_distance import haversine_distance as _haversine_distance


def build_folder_gps_seam_summary(
    assignments: list[FileAssignment],
    block_order: dict[str, int] | None,
    media_files: list[Path] | None = None,
) -> dict[str, Any] | None:
    """Return seam metadata when a folder spans non-adjacent GPS blocks.

    Args:
        assignments: File assignments for the folder set.
        block_order: Optional block ordering map used to decide whether a block transition is
            adjacent or a hard seam.
        media_files: Optional local media paths for timestamp gap analysis.

    Returns:
        A seam summary payload, or ``None`` when no hard seam is detected.
    """
    if block_order is None or not assignments:
        return None

    non_unknown_ranges = [
        (start_idx, end_idx, block, count)
        for start_idx, end_idx, block, count in compress_value_ranges(
            assignments,
            get_value=lambda assignment: assignment.dominant_block,
        )
        if block != UNKNOWN_BLOCK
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
        pairwise(block_sequence),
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


def _locate_seam_boundary(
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


__all__ = ["build_folder_gps_seam_summary"]
