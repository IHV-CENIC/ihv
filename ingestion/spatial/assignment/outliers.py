"""Launch and landing GPS outlier handling for spatial assignment.

M3M and Mini flights can include a tiny tail of images near common launch or
landing blocks. This module owns the policy for separating those incidental
H2/H4/I hits from the block counts used by the spatial assignment decision.
"""

from __future__ import annotations

from collections.abc import Mapping

from ingestion.spatial.blocks.hit_summaries import ordered_block_count_payload

TAKEOFF_LANDING_OUTLIER_BLOCKS = frozenset({"H2", "H4", "I"})
TAKEOFF_LANDING_OUTLIER_RATIO = 0.01


def split_takeoff_landing_outlier_counts(
    block_counts: Mapping[str, int],
    point_count: int,
) -> tuple[dict[str, int], dict[str, int]]:
    """Return assignment counts with tiny launch/landing blocks separated.

    The rule only suppresses combined H2/H4/I evidence when those hits are
    below 1% of the valid GPS point count and at least one non-outlier block
    remains. Single-block evidence is preserved so small sets still assign
    normally.

    Args:
        block_counts: Per-block GPS polygon hit counts.
        point_count: Number of valid GPS points considered for assignment.

    Returns:
        A pair of ``(retained_counts, ignored_counts)`` ordered for stable
        report payloads.
    """

    ordered_counts = ordered_block_count_payload(block_counts)
    if point_count <= 0 or len(ordered_counts) <= 1:
        return ordered_counts, {}

    eligible_outliers = {
        block_id: count
        for block_id, count in ordered_counts.items()
        if block_id.strip().upper() in TAKEOFF_LANDING_OUTLIER_BLOCKS
    }
    if (
        not eligible_outliers
        or sum(eligible_outliers.values()) / point_count >= TAKEOFF_LANDING_OUTLIER_RATIO
    ):
        return ordered_counts, {}

    retained = {
        block_id: count
        for block_id, count in ordered_counts.items()
        if block_id not in eligible_outliers
    }
    if not retained:
        return ordered_counts, {}
    return retained, eligible_outliers


__all__ = [
    "TAKEOFF_LANDING_OUTLIER_BLOCKS",
    "TAKEOFF_LANDING_OUTLIER_RATIO",
    "split_takeoff_landing_outlier_counts",
]
