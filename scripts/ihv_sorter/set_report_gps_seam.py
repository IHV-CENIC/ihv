"""Hard block-transition summary policy for folder-set sorter reports.

This module owns the report payload that explains hard jumps between non-adjacent vineyard
blocks inside one folder set. Timestamp/GPS boundary measurement lives in
``set_report_seam_analysis`` and range compression remains in ``set_report_ranges``.
"""

from __future__ import annotations

from pathlib import Path
from itertools import pairwise
from typing import Any

import scripts.ihv_sorter.set_report_seam_analysis as _set_report_seam_analysis
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.models import FileAssignment
from scripts.ihv_sorter.set_report_ranges import compress_value_ranges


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
        seam_analysis = _set_report_seam_analysis.locate_seam_boundary(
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
