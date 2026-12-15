"""Tests for spatial assignment launch/landing outlier handling."""

from __future__ import annotations

from ingestion.spatial.assignment.block_assignment import assign_points_to_block
from tests.support.spatial_assignment_test_support import spatial_boundaries as _boundaries

from ingestion.spatial.assignment.outliers import (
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


def test_assign_points_to_block_ignores_tiny_takeoff_landing_block_outliers() -> None:
    """Tiny H2/H4/I tails should not make an otherwise clean flight mixed."""

    polygons = {
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 119
    h4_takeoff_point = [(-122.4401, 38.5001)]

    assignment = assign_points_to_block(h5_points + h4_takeoff_point, _boundaries(polygons))

    assert assignment["assignment_confidence"] == "high"
    assert assignment["assignment_method"] == "gps_polygon_intersection"
    assert assignment["block_id"] == "H5"
    assert assignment["block_counts"] == {"H5": 119}
    assert assignment["ignored_block_counts"] == {"H4": 1}
    assert assignment["ignored_block_outlier_threshold_ratio"] == 0.01


def test_assign_points_to_block_keeps_one_percent_takeoff_landing_hits_in_review() -> None:
    """The takeoff/landing outlier rule is strict and only applies below 1%."""

    polygons = {
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 99
    h4_takeoff_point = [(-122.4401, 38.5001)]

    assignment = assign_points_to_block(h5_points + h4_takeoff_point, _boundaries(polygons))

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["block_counts"] == {"H4": 1, "H5": 99}
    assert "ignored_block_counts" not in assignment


def test_assign_points_to_block_applies_outlier_ratio_to_combined_tail() -> None:
    """Multiple tiny launch/landing blocks are compared as one combined tail."""

    polygons = {
        "H2": [[(-122.48, 38.49), (-122.46, 38.49), (-122.46, 38.51), (-122.48, 38.51)]],
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 198
    launch_landing_points = [(-122.4701, 38.5001), (-122.4401, 38.5001)]

    assignment = assign_points_to_block(
        h5_points + launch_landing_points,
        _boundaries(polygons),
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_counts"] == {"H2": 1, "H4": 1, "H5": 198}
    assert "ignored_block_counts" not in assignment
