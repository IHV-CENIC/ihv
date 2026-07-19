"""GPS seam analysis for folder-set sorter reports.

This module owns the report payload that explains hard jumps between non-adjacent
vineyard blocks inside one folder set. Range compression remains in
``set_report_ranges`` so chunk builders can reuse it without depending on seam policy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.kml_blocks import UNKNOWN_BLOCK
from scripts.ihv_sorter.kml_distance import haversine_dist_m
from scripts.ihv_sorter.models import FileAssignment
from scripts.ihv_sorter.set_report_ranges import compress_value_ranges


def _locate_seam_boundary(
    assignments: list[FileAssignment],
    from_idx: int,
    to_idx: int,
    *,
    media_files: list[Path] | None,
) -> dict[str, Any]:
    """Pinpoint the strongest timestamp and GPS evidence around a seam.

    Checks each consecutive file pair in ``[from_idx, to_idx]`` using 0-based inclusive
    indices. Timestamp and GPS evidence are independent, so they may identify different
    file pairs when UNKNOWN-assigned files sit between the two known block regions.

    Args:
        assignments: Ordered file assignments for the folder set.
        from_idx: Index of the last file in the before-block run.
        to_idx: Index of the first file in the after-block run.
        media_files: Optional local media paths used for timestamp gap analysis.

    Returns:
        A seam-analysis payload containing the strongest timestamp and GPS evidence that
        could be derived from the provided assignments and media paths.
    """
    by_name: dict[str, Path] = {}
    if media_files is not None:
        by_name = {file_path.name: file_path for file_path in media_files}

    best_ts: tuple[int, float] | None = None
    best_gps: tuple[int, float] | None = None

    for index in range(from_idx, to_idx):
        asgn_a = assignments[index]
        asgn_b = assignments[index + 1]

        if by_name:
            path_a = by_name.get(asgn_a.file_name)
            path_b = by_name.get(asgn_b.file_name)
            if path_a is not None and path_b is not None:
                try:
                    gap_s = abs(path_b.stat().st_mtime - path_a.stat().st_mtime)
                except OSError:
                    pass
                else:
                    if best_ts is None or gap_s > best_ts[1]:
                        best_ts = (index, gap_s)

        if asgn_a.gps_point is not None and asgn_b.gps_point is not None:
            lon_a, lat_a = asgn_a.gps_point
            lon_b, lat_b = asgn_b.gps_point
            dist_m = haversine_dist_m(lon_a, lat_a, lon_b, lat_b)
            if best_gps is None or dist_m > best_gps[1]:
                best_gps = (index, dist_m)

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


__all__ = ["build_folder_gps_seam_summary"]
