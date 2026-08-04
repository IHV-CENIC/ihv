"""Tests for GPS-footprint boundary containment and field adjacency."""

from __future__ import annotations

from pathlib import Path

from map.ingestion import (
    spatial_boundary_fit,
    spatial_boundary_geometry,
    spatial_footprint_geometry,
    spatial_geometry,
)
from map.ingestion.spatial_boundary_fit import build_boundary_fit_analysis


def test_spatial_geometry_owners_are_direct() -> None:
    """Keep footprint construction and polygon measurement out of report policy."""

    assert spatial_footprint_geometry.__all__ == [
        "build_convex_footprint_segments",
        "convex_footprint_polygon",
        "footprint_geojson",
    ]
    assert spatial_boundary_geometry.__all__ == ["boundary_match", "field_components"]
    assert spatial_boundary_fit.__all__ == [
        "FIELD_ADJACENCY_TOLERANCE_M",
        "boundary_fit_best_match",
        "boundary_match_by_id",
        "build_boundary_fit_analysis",
    ]
    for implementation_name in (
        "boundary_match",
        "build_convex_footprint_segments",
        "convex_footprint_polygon",
        "field_components",
        "footprint_geojson",
    ):
        assert not hasattr(spatial_boundary_fit, implementation_name)
    assert not hasattr(spatial_geometry, "convex_footprint_polygon")
    source = Path(spatial_geometry.__file__).read_text(encoding="utf-8")
    assert "from map.ingestion.spatial_footprint_geometry import" in source
    assert "from map.ingestion.spatial_boundary_fit import" not in source


def test_boundary_fit_selects_smallest_contained_field() -> None:
    """A field fully inside a footprint outranks a larger partial UgCS boundary."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.44, 38.48), (-122.36, 38.48), (-122.36, 38.52), (-122.44, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    points = [
        (-122.412, 38.488),
        (-122.388, 38.488),
        (-122.388, 38.512),
        (-122.412, 38.512),
    ]

    fit = build_boundary_fit_analysis(points, polygons)

    assert fit is not None
    assert fit["contained_field_blocks"] == ["H5"]
    assert fit["contained_route_boundaries"] == []
    assert fit["smallest_contained_boundary"]["block_id"] == "H5"
    assert fit["smallest_contained_boundary"]["contained"] is True


def test_boundary_fit_components_distinguish_nonadjacent_fields() -> None:
    """Touching fields share a component while a separated field is a split signal."""

    polygons = {
        "A": [[(0.0, 0.0), (0.001, 0.0), (0.001, 0.001), (0.0, 0.001)]],
        "B": [[(0.001, 0.0), (0.002, 0.0), (0.002, 0.001), (0.001, 0.001)]],
        "C": [[(0.01, 0.0), (0.011, 0.0), (0.011, 0.001), (0.01, 0.001)]],
    }
    points = [(-0.001, -0.001), (0.012, -0.001), (0.012, 0.002), (-0.001, 0.002)]

    fit = build_boundary_fit_analysis(points, polygons)

    assert fit is not None
    assert fit["contained_field_blocks"] == ["A", "B", "C"]
    assert fit["contained_field_block_components"] == [["A", "B"], ["C"]]
    assert fit["contained_field_blocks_connected"] is False


def test_boundary_fit_drops_short_endpoint_after_implausible_jump() -> None:
    """A detached landing point must not stretch the footprint across another block."""

    polygons = {
        "F": [_square(-122.0, 38.5, 0.00004)],
        "G": [_square(-121.998, 38.5, 0.00002)],
    }
    points = [*_capture_ring(-122.0, 38.5), (-121.996, 38.5)]

    fit = build_boundary_fit_analysis(points, polygons)

    assert fit is not None
    assert fit["contained_field_blocks"] == ["F"]
    assert [item["block_id"] for item in fit["boundaries"]] == ["F"]
    assert fit["footprint_input_point_count"] == 9
    assert fit["footprint_point_count"] == 8
    assert fit["point_filter"]["excluded_ranges"] == [
        {
            "start_index": 8,
            "end_index": 8,
            "point_count": 1,
            "reason": "short_disconnected_endpoint_segment",
        }
    ]
    assert fit["point_filter"]["discontinuities"][0]["distance_m"] > 300


def test_boundary_fit_keeps_substantive_disconnected_segments_without_bridging() -> None:
    """Separate capture runs remain visible without filling the empty area between them."""

    polygons = {
        "A": [_square(-122.0, 38.5, 0.00003)],
        "B": [_square(-121.998, 38.5, 0.00002)],
        "C": [_square(-121.996, 38.5, 0.00003)],
    }
    points = [
        *_capture_ring(-122.0, 38.5)[:6],
        *_capture_ring(-121.996, 38.5)[:6],
    ]

    fit = build_boundary_fit_analysis(points, polygons)

    assert fit is not None
    assert fit["footprint"]["type"] == "MultiPolygon"
    assert fit["footprint_segment_count"] == 2
    assert fit["contained_field_blocks"] == ["A", "C"]
    assert [item["block_id"] for item in fit["boundaries"]] == ["A", "C"]
    assert fit["point_filter"]["excluded_point_count"] == 0


def test_boundary_fit_trims_known_home_block_points_at_sequence_start() -> None:
    """A few leading H2/H4/I samples do not expand a different field's footprint."""

    polygons = {
        "F": [_square(-122.0, 38.5, 0.00004)],
        "H4": [_square(-122.0005, 38.5, 0.00004)],
    }
    points = [
        (-122.00051, 38.5),
        (-122.00049, 38.5),
        *_capture_ring(-122.0, 38.5)[:6],
        (-122.0, 38.5),
    ]

    fit = build_boundary_fit_analysis(points, polygons)

    assert fit is not None
    assert fit["contained_field_blocks"] == ["F"]
    assert fit["footprint_point_count"] == 7
    assert fit["point_filter"]["excluded_ranges"] == [
        {
            "start_index": 0,
            "end_index": 1,
            "point_count": 2,
            "reason": "home_block_endpoint",
        }
    ]


def _square(lon: float, lat: float, radius: float) -> list[tuple[float, float]]:
    corners = [
        (lon - radius, lat - radius),
        (lon + radius, lat - radius),
        (lon + radius, lat + radius),
        (lon - radius, lat + radius),
    ]
    return [*corners, corners[0]]


def _capture_ring(lon: float, lat: float) -> list[tuple[float, float]]:
    radius = 0.00008
    return [
        (lon - radius, lat - radius),
        (lon, lat - radius),
        (lon + radius, lat - radius),
        (lon + radius, lat + radius),
        (lon, lat + radius),
        (lon - radius, lat + radius),
        (lon - radius, lat),
        (lon + radius, lat),
    ]
