"""Drone footprint containment, partial coverage, and point identity regressions."""

from __future__ import annotations

from ingestion.spatial.assignment.block_assignment import assign_points_to_block
from tests.support.spatial_assignment_test_support import (
    M3M_MULTISPECTRAL_CONTEXT,
    MINI_RGB_CONTEXT,
    spatial_boundaries as _boundaries,
)


def test_contained_field_without_route_majority_needs_point_identity() -> None:
    """A tiny enclosed field cannot auto-route a multi-block capture by geometry alone."""

    polygons = {
        "Q": [
            [
                (-122.8991, 38.4549),
                (-122.8989, 38.4549),
                (-122.8989, 38.4551),
                (-122.8991, 38.4551),
            ]
        ]
    }
    points = [
        (-122.8995, 38.4545),
        (-122.8990, 38.4545),
        (-122.8985, 38.4545),
        (-122.8985, 38.4555),
        (-122.8990, 38.4555),
        (-122.8995, 38.4555),
        (-122.8905, 38.4595),
        (-122.8900, 38.4595),
        (-122.8895, 38.4595),
        (-122.8895, 38.4605),
        (-122.8900, 38.4605),
        (-122.8905, 38.4605),
    ]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "contained_field_low_identity"
    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] is None
    assert assignment["best_fit"]["block_id"] == "Q"
    assert assignment["best_fit"]["identity_percent"] < 50


def test_partial_best_fit_prefers_top_field_identity_over_boundary_coverage() -> None:
    """Partial best-fit follows the leading field point evidence when no route dominates."""

    polygons = {
        "H3": [[(0.5, -0.5), (1.5, -0.5), (1.5, 1.5), (0.5, 1.5)]],
        "H5": [[(-0.5, -0.5), (4.5, -0.5), (4.5, 1.5), (-0.5, 1.5)]],
    }
    points = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (4, 1), (0, 1)]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "partial_boundary_coverage"
    assert assignment["block_counts"] == {"H3": 1, "H5": 7}
    assert assignment["best_fit"]["block_id"] == "H5"
    assert assignment["best_fit"]["coverage_completeness"] == "partial"


def test_drone_assignment_ignores_detached_endpoint_hull_bridge() -> None:
    """A distant final sidecar point cannot make an unvisited block the suggestion."""

    polygons = {
        "F": [
            [
                (-122.00004, 38.49996),
                (-121.99996, 38.49996),
                (-121.99996, 38.50004),
                (-122.00004, 38.50004),
            ]
        ],
        "G": [
            [
                (-121.99802, 38.49998),
                (-121.99798, 38.49998),
                (-121.99798, 38.50002),
                (-121.99802, 38.50002),
            ]
        ],
    }
    mission_points = [
        (-122.00008, 38.49992),
        (-121.99992, 38.49992),
        (-121.99992, 38.50008),
        (-122.00008, 38.50008),
        (-122.00002, 38.49998),
        (-121.99998, 38.49998),
        (-121.99998, 38.50002),
        (-122.00002, 38.50002),
        (-122.00001, 38.49999),
        (-121.99999, 38.49999),
        (-121.99999, 38.50001),
        (-122.00001, 38.50001),
    ]

    assignment = assign_points_to_block(
        [*mission_points, (-121.996, 38.5)],
        _boundaries(polygons),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "medium"
    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "F"
    assert assignment["suggested_block_id"] == "F"
    assert assignment["block_counts"] == {"F": 8}
    point_filter = assignment["boundary_fit"]["point_filter"]
    assert point_filter["input_point_count"] == 13
    assert point_filter["retained_point_count"] == 12
    assert point_filter["excluded_point_count"] == 1


def test_partial_drone_footprint_uses_strict_point_majority_not_ratio_denominators() -> None:
    """Partial boundaries with different sample counts cannot override a clear majority."""

    polygons = {
        "H5": [[(0, 0), (2, 0), (2, 2), (0, 2)]],
        "H6": [[(4, 0), (4.2, 0), (4.2, 0.2), (4, 0.2)]],
    }
    points = [
        (0.2, 0.2),
        (0.6, 0.2),
        (1.0, 0.2),
        (1.4, 0.2),
        (1.6, 0.4),
        (1.0, 0.5),
        (0.4, 0.4),
        (4.1, 0.1),
    ]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons),
        capture_context=MINI_RGB_CONTEXT,
    )

    assert assignment["assignment_method"] == "partial_boundary_coverage"
    assert assignment["block_counts"] == {"H5": 7, "H6": 1}
    assert assignment["suggested_block_id"] == "H5"
    assert assignment["best_fit"]["block_id"] == "H5"
    assert "strict GPS point majority" in assignment["reasons"][0]


def test_single_contained_block_allows_ordinary_adjacent_block_overlap() -> None:
    """A few adjacent hits do not defeat one fully contained target footprint."""

    polygons = {
        "H4": [[(0, 0), (1, 0), (1, 1), (0, 1)]],
        "H5": [[(1, 0), (2, 0), (2, 1), (1, 1)]],
    }
    points = [
        (-0.2, -0.2),
        (1.2, -0.2),
        (1.2, 1.2),
        (-0.2, 1.2),
        (0.2, 0.2),
        (0.8, 0.8),
        (1.1, 0.5),
    ]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons),
        capture_context=MINI_RGB_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H4"
    assert assignment["block_counts"] == {"H4": 2, "H5": 1}
