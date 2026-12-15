"""Point-majority, multi-block review, and nearest-block assignment regressions."""

from __future__ import annotations

from ingestion.spatial.assignment.block_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from ingestion.spatial.capture.context import SpatialCaptureContext
from tests.support.spatial_assignment_test_support import (
    I360_CONTEXT,
    spatial_boundaries as _boundaries,
)


PHONE_CONTEXT = SpatialCaptureContext.from_values(
    source="phone",
    asset_class="drone_rgb_image",
    modality="rgb",
)


def test_assign_points_to_block_from_single_polygon() -> None:
    """GPS points inside one block produce a high-confidence assignment."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        _boundaries(polygons),
        boundary_source="fixture",
    )

    assert assignment == {
        "assignment_confidence": "high",
        "assignment_method": "gps_polygon_intersection",
        "block_counts": {"H4": 2},
        "block_id": "H4",
        "boundary_source": "fixture",
        "point_count": 2,
        "reasons": [],
        "suggested_block_id": "H4",
        "unmatched_point_count": 0,
    }


def test_assign_points_to_block_keeps_multi_block_hits_in_review() -> None:
    """Multi-block GPS evidence should not auto-route a destructive sorting candidate."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.3900, 38.5000), (-122.4101, 38.5001)],
        _boundaries(polygons),
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "A"
    assert assignment["reasons"] == ["GPS points intersect multiple blocks"]


def test_i360_majority_gps_hits_assign_one_block() -> None:
    """I360 videos route to their sole majority GPS block instead of splitting."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.4101, 38.5001), (-122.3900, 38.5000)],
        _boundaries(polygons),
        capture_context=I360_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "high"
    assert assignment["assignment_method"] == "i360_majority_gps_polygon_intersection"
    assert assignment["block_id"] == "A"
    assert assignment["block_counts"] == {"A": 2, "B": 1}
    assert candidate_block_id_for_assignment(assignment) == "A"


def test_i360_needs_a_majority_of_all_gps_points() -> None:
    """A few in-block I360 hits cannot outweigh mostly outside-polygon GPS."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.3900, 38.5000), (-122.3600, 38.5000)] * 2,
        _boundaries(polygons),
        capture_context=I360_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "tied_gps_block_counts"
    assert assignment["block_id"] is None


def test_phone_majority_gps_hits_assign_exactly_one_block() -> None:
    """Loose phone media follows the single-block source policy."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.4101, 38.5001), (-122.3900, 38.5000)],
        _boundaries(polygons),
        capture_context=PHONE_CONTEXT,
    )

    assert assignment["assignment_method"] == (
        "single_block_source_majority_gps_polygon_intersection"
    )
    assert assignment["block_id"] == "A"
    assert candidate_block_id_for_assignment(assignment) == "A"


def test_assign_points_to_block_uses_shared_nearest_block_geometry() -> None:
    """GPS points outside polygons still receive a nearest-block review suggestion."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block([(-122.38, 38.52)], _boundaries(polygons))

    assert assignment["assignment_method"] == "nearest_block_review"
    assert assignment["suggested_block_id"] == "H4"
    assert assignment["nearest_block"] == "H4"
    assert assignment["nearest_block_distance_m"] > 0
