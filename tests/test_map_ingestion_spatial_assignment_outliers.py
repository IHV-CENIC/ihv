"""Tests for spatial assignment launch/landing outlier handling."""

from __future__ import annotations

from map.ingestion.spatial_assignment_outliers import (
    TAKEOFF_LANDING_OUTLIER_RATIO,
    split_takeoff_landing_outlier_counts,
)


def test_split_takeoff_landing_outlier_counts_separates_tiny_tail() -> None:
    """Sub-1% H2/H4/I evidence is ignored when another block remains."""

    retained, ignored = split_takeoff_landing_outlier_counts(
        {"H5": 119, "H4": 1},
        120,
    )

    assert retained == {"H5": 119}
    assert ignored == {"H4": 1}
    assert TAKEOFF_LANDING_OUTLIER_RATIO == 0.01


def test_split_takeoff_landing_outlier_counts_keeps_strict_one_percent() -> None:
    """Exactly 1% launch/landing evidence stays in assignment review counts."""

    retained, ignored = split_takeoff_landing_outlier_counts(
        {"H5": 99, "H4": 1},
        100,
    )

    assert retained == {"H4": 1, "H5": 99}
    assert ignored == {}


def test_split_takeoff_landing_outlier_counts_preserves_only_block_evidence() -> None:
    """The policy must not discard the only block hit evidence for a set."""

    retained, ignored = split_takeoff_landing_outlier_counts({"I": 2}, 200)

    assert retained == {"I": 2}
    assert ignored == {}
