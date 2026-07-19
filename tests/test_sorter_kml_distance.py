"""Tests for sorter KML distance helpers."""

from __future__ import annotations

import pytest

from scripts.ihv_sorter.kml_distance import (
    haversine_dist_m,
    nearest_block_across_points,
    nearest_block_for_point,
)


def test_nearest_block_for_point_uses_closest_polygon_vertex() -> None:
    """Verify nearest-block lookup chooses the closest polygon vertex."""
    polygons = {
        "Far": [[(-122.5, 38.5), (-122.5, 38.6)]],
        "Near": [[(-122.4001, 38.5001), (-122.4, 38.5002)]],
    }

    nearest = nearest_block_for_point(-122.4, 38.5, polygons)

    assert nearest is not None
    assert nearest[0] == "Near"
    assert nearest[1] < 20


def test_nearest_block_across_points_picks_minimum_distance() -> None:
    """Verify collection lookup returns the nearest block across all points."""
    polygons = {"H2": [[(-122.4, 38.5)]], "H4": [[(-122.3, 38.6)]]}

    nearest = nearest_block_across_points(
        [(-122.39, 38.49), (-122.30001, 38.60001)],
        polygons,
    )

    assert nearest is not None
    assert nearest[0] == "H4"


def test_haversine_distance_is_zero_for_same_point() -> None:
    """Verify the distance helper returns zero for identical coordinates."""
    assert haversine_dist_m(-122.4, 38.5, -122.4, 38.5) == pytest.approx(0.0)
