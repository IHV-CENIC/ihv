"""Route eligibility, route identity, and competing field evidence regressions."""

from __future__ import annotations

from ingestion.spatial.assignment.block_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from ingestion.spatial.capture.context import SpatialCaptureContext
from tests.support.spatial_assignment_test_support import (
    I360_CONTEXT,
    M3M_MULTISPECTRAL_CONTEXT,
    MINI_RGB_CONTEXT,
    spatial_boundaries as _boundaries,
)


LOW_ALTITUDE_M3M_MULTISPECTRAL_CONTEXT = SpatialCaptureContext.from_values(
    source="m3m",
    asset_class="drone_multispectral",
    modality="multispectral",
    average_altitude_m=50.0,
    altitude_summary={
        "altitude_count": 1,
        "average_altitude_m": 50.0,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
    },
)


def test_assign_points_to_block_best_fit_prefers_field_block_over_route_boundary() -> None:
    """A single field block should not be hidden by an overlapping UgCS route boundary."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [
            (-122.412, 38.488),
            (-122.388, 38.488),
            (-122.388, 38.512),
            (-122.412, 38.512),
            (-122.405, 38.495),
            (-122.395, 38.495),
            (-122.395, 38.505),
            (-122.405, 38.505),
        ],
        _boundaries(polygons, route_ids={"Big 1/Still boundary"}),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H5"
    assert assignment["best_fit"]["block_id"] == "H5"
    assert assignment["best_fit"]["boundary_type"] == "vineyard_block"
    assert assignment["assignment_confidence"] == "medium"
    assert assignment["best_fit"]["confidence"] == "low"
    assert assignment["best_fit"]["identity_confidence"] == "low"
    assert assignment["best_fit"]["coverage_completeness"] == "complete"


def test_assign_points_to_block_best_fit_selects_route_when_no_field_dominates() -> None:
    """A multi-field set can fit a UgCS route boundary better than either field block."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.45, 38.48), (-122.41, 38.48), (-122.41, 38.52), (-122.45, 38.52)]
        ],
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.43, 38.49), (-122.41, 38.49), (-122.41, 38.51), (-122.43, 38.51)]],
    }

    assignment = assign_points_to_block(
        [
            (-122.452, 38.478),
            (-122.408, 38.478),
            (-122.408, 38.522),
            (-122.452, 38.522),
        ],
        _boundaries(polygons, route_ids={"Big 1/Still boundary"}),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "multi_block_boundary_containment"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] is None
    assert assignment["suggested_route_boundary_id"] == "Big 1/Still boundary"
    assert assignment["best_fit"]["route_boundary_id"] == "Big 1/Still boundary"
    assert assignment["best_fit"]["boundary_type"] == "ugcs_route_boundary"
    assert assignment["boundary_fit"]["contained_field_blocks"] == ["H4", "H5"]
    assert assignment["boundary_fit"]["contained_field_blocks_connected"] is True


def test_assign_points_to_block_filters_big_route_boundaries_for_mini_sets() -> None:
    """Big-number route boundaries should not affect mini or i360 block assignment."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [
            (-122.412, 38.488),
            (-122.388, 38.488),
            (-122.388, 38.512),
            (-122.412, 38.512),
        ],
        _boundaries(polygons, route_ids={"Big 1/Still boundary"}),
        capture_context=MINI_RGB_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H5"
    assert assignment["boundary_fit"]["contained_route_boundaries"] == []

    i360_assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        _boundaries(polygons, route_ids={"Big 1/Still boundary"}),
        capture_context=I360_CONTEXT,
    )

    assert i360_assignment["assignment_method"] == "gps_polygon_intersection"
    assert i360_assignment["block_id"] == "H5"
    assert i360_assignment["block_counts"] == {"H5": 2}
    assert "best_fit" not in i360_assignment


def test_assign_points_to_block_filters_big_routes_without_high_agl_altitude() -> None:
    """M3M multispectral sets need >50 m average altitude to use Big routes."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [
            (-122.412, 38.488),
            (-122.388, 38.488),
            (-122.388, 38.512),
            (-122.412, 38.512),
        ],
        _boundaries(polygons, route_ids={"Big 1/Still boundary"}),
        capture_context=LOW_ALTITUDE_M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H5"
    assert assignment["boundary_fit"]["contained_route_boundaries"] == []


def test_dominant_route_boundary_is_not_sorting_candidate_block() -> None:
    """Route boundary matches are report evidence, not canonical sorting blocks."""

    polygons = {
        "Big 2/Still boundary": [
            [(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]
        ],
    }

    assignment = assign_points_to_block(
        [
            (-122.452, 38.488),
            (-122.428, 38.488),
            (-122.428, 38.512),
            (-122.452, 38.512),
        ],
        _boundaries(polygons, route_ids={"Big 2/Still boundary"}),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "gps_footprint_contains_route_boundary"
    assert assignment["block_id"] is None
    assert assignment["route_boundary_id"] == "Big 2/Still boundary"
    assert assignment["block_counts"] == {}
    assert assignment["boundary_fit"]["contained_route_boundaries"] == ["Big 2/Still boundary"]
    assert assignment["best_fit"]["boundary_type"] == "ugcs_route_boundary"
    assert candidate_block_id_for_assignment(assignment) is None


def test_partial_route_coverage_can_have_high_identity_confidence() -> None:
    """Route identity and boundary-coverage completeness are reported separately."""

    polygons = {
        "Big 2/Still boundary": [
            [(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]
        ],
    }
    points = [
        (-122.441, 38.499),
        (-122.439, 38.499),
        (-122.440, 38.501),
        (-122.442, 38.501),
    ]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons, route_ids={"Big 2/Still boundary"}),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "partial_boundary_coverage"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] is None
    assert assignment["suggested_route_boundary_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["route_boundary_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["confidence"] == "high"
    assert assignment["best_fit"]["identity_confidence"] == "high"
    assert assignment["best_fit"]["coverage_completeness"] == "partial"
    assert candidate_block_id_for_assignment(assignment) is None


def test_contained_field_with_route_dominant_points_stays_in_review() -> None:
    """Containing a small field cannot override a route-dominant capture identity."""

    polygons = {
        "Big 2/Still boundary": [[(-1, -1), (5, -1), (5, 2), (-1, 2)]],
        "H3": [[(1.8, 0.1), (2.2, 0.1), (2.2, 0.3), (1.8, 0.3)]],
    }
    points = [(0, 0), (1.5, 0), (2, 0), (2.5, 0), (4, 0), (4, 1), (0, 1)]

    assignment = assign_points_to_block(
        points,
        _boundaries(polygons, route_ids={"Big 2/Still boundary"}),
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "contained_field_low_identity"
    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] is None
    assert assignment["suggested_route_boundary_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["identity_confidence"] == "low"
    assert assignment["best_fit"]["coverage_completeness"] == "complete"
