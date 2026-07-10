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
DEFAULT_DOMINANT_FIELD_BLOCK_RATIO = 0.95
DEFAULT_DOMINANT_FIELD_SPILLOVER_RATIO = 0.05
DEFAULT_MAX_SPLIT_SECTION_COUNT = 3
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
        dominant_field_block_ratio: Minimum share of total GPS evidence that
            makes one field block too dominant to generate split rows.
        dominant_field_spillover_ratio: Maximum cumulative share of total GPS
            evidence allowed in all non-dominant field blocks before the set is
            still considered a split candidate.
        max_split_section_count: Maximum number of ordered sections that can be
            treated as one actionable split candidate.
        home_point_context_blocks: Block IDs commonly used as launch, landing,
            or home-point context for drone captures.
    """

    max_overlap_ratio: float = DEFAULT_MAX_SPLIT_OVERLAP_RATIO
    min_block_point_count: int = DEFAULT_MIN_BLOCK_POINT_COUNT
    context_outlier_ratio: float = DEFAULT_CONTEXT_OUTLIER_RATIO
    context_outlier_min_points: int = DEFAULT_CONTEXT_OUTLIER_MIN_POINTS
    dominant_field_block_ratio: float = DEFAULT_DOMINANT_FIELD_BLOCK_RATIO
    dominant_field_spillover_ratio: float = DEFAULT_DOMINANT_FIELD_SPILLOVER_RATIO
    max_split_section_count: int = DEFAULT_MAX_SPLIT_SECTION_COUNT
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

    def dominant_field_block(
        self,
        block_counts: Mapping[str, int],
        total_point_count: int,
    ) -> str | None:
        """Return a dominant field block that should not be split, if present.

        Args:
            block_counts: Candidate field-block counts after route boundaries
                and shared context blocks have been removed.
            total_point_count: Total ordered GPS evidence count for the set.

        Returns:
            The dominant block ID when one block exceeds the dominant threshold
            and all remaining field blocks stay below the spillover threshold;
            otherwise ``None``.
        """

        if total_point_count <= 0 or len(block_counts) < 2:
            return None
        positive_counts = {
            str(block_id): _positive_int(count)
            for block_id, count in block_counts.items()
            if str(block_id).strip() and _positive_int(count) > 0
        }
        if len(positive_counts) < 2:
            return None
        dominant_block, dominant_count = max(
            sorted(positive_counts.items()),
            key=lambda item: item[1],
        )
        spillover_count = sum(positive_counts.values()) - dominant_count
        dominant_ratio = dominant_count / total_point_count
        spillover_ratio = spillover_count / total_point_count
        if (
            dominant_ratio > self.dominant_field_block_ratio
            and spillover_ratio < self.dominant_field_spillover_ratio
        ):
            return dominant_block
        return None


def _positive_int(value: object) -> int:
    """Return a positive integer from a payload value, or zero."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


__all__ = [
    "DEFAULT_CONTEXT_OUTLIER_MIN_POINTS",
    "DEFAULT_CONTEXT_OUTLIER_RATIO",
    "DEFAULT_DOMINANT_FIELD_BLOCK_RATIO",
    "DEFAULT_DOMINANT_FIELD_SPILLOVER_RATIO",
    "DEFAULT_MAX_SPLIT_OVERLAP_RATIO",
    "DEFAULT_MAX_SPLIT_SECTION_COUNT",
    "DEFAULT_MIN_BLOCK_POINT_COUNT",
    "HOME_POINT_CONTEXT_BLOCKS",
    "SplitCandidatePolicy",
]
