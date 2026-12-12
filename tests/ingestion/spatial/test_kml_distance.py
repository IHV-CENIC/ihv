"""Tests for the shared KML nearest-block distance helpers."""

from __future__ import annotations

from ingestion.spatial import kml_distance
from ingestion.spatial.kml_distance import (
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


def test_sorter_distance_owner_exposes_only_nearest_block_policy() -> None:
    """Keep unit-selected Haversine math on the shared repository owner."""

    assert kml_distance.__all__ == [
        "nearest_block_across_points",
        "nearest_block_for_point",
    ]
    assert not hasattr(kml_distance, "haversine_dist_m")
