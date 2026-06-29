"""Threshold policy for report-level split-candidate detection.

The split-candidate detector has two responsibilities that should stay
separate: deciding whether ordered GPS evidence is split-worthy, and applying
the tunable thresholds that protect against noisy home-point context or
high-overlap revisits. This module owns those thresholds and policy helpers.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_MAX_SPLIT_OVERLAP_RATIO = 0.25
DEFAULT_MIN_BLOCK_POINT_COUNT = 2
DEFAULT_CONTEXT_OUTLIER_RATIO = 0.02
DEFAULT_CONTEXT_OUTLIER_MIN_POINTS = 3
HOME_POINT_CONTEXT_BLOCKS = frozenset({"H2", "H4", "I"})


@dataclass(frozen=True)
class SplitCandidatePolicy:
    """Thresholds used while deciding whether a mixed GPS set can be split.

    Attributes:
        max_overlap_ratio: Maximum share of candidate points allowed in later
            revisits to blocks already seen earlier.
        min_block_point_count: Minimum candidate GPS points required for every
            split block.
        context_outlier_ratio: Fractional threshold for treating home-point
            blocks as shared context instead of split sections.
        context_outlier_min_points: Absolute minimum threshold for shared
            context block detection.
        home_point_context_blocks: Block IDs commonly used as launch, landing,
            or home-point context for drone captures.
    """

    max_overlap_ratio: float = DEFAULT_MAX_SPLIT_OVERLAP_RATIO
    min_block_point_count: int = DEFAULT_MIN_BLOCK_POINT_COUNT
    context_outlier_ratio: float = DEFAULT_CONTEXT_OUTLIER_RATIO
    context_outlier_min_points: int = DEFAULT_CONTEXT_OUTLIER_MIN_POINTS
    home_point_context_blocks: frozenset[str] = HOME_POINT_CONTEXT_BLOCKS

    def context_outlier_blocks(
        self,
        block_counts: Mapping[str, int],
        point_count: int,
    ) -> set[str]:
        """Return home-point blocks that should be shared context, not sections.

        Args:
            block_counts: Candidate field-block hit counts before context
                filtering.
            point_count: Count of candidate field-block points represented by
                ``block_counts``.

        Returns:
            Block IDs whose counts are small enough to duplicate with every
            approved split section instead of becoming their own split block.
        """

        if point_count <= 0 or len(block_counts) <= 2:
            return set()
        threshold = max(
            self.context_outlier_min_points,
            int(point_count * self.context_outlier_ratio),
        )
        return {
            block_id
            for block_id, count in block_counts.items()
            if block_id.strip().upper() in self.home_point_context_blocks
            and count <= threshold
        }


__all__ = [
    "DEFAULT_CONTEXT_OUTLIER_MIN_POINTS",
    "DEFAULT_CONTEXT_OUTLIER_RATIO",
    "DEFAULT_MAX_SPLIT_OVERLAP_RATIO",
    "DEFAULT_MIN_BLOCK_POINT_COUNT",
    "HOME_POINT_CONTEXT_BLOCKS",
    "SplitCandidatePolicy",
]
