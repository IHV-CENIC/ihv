"""Direct spatial-assignment API and record-owner boundary regressions."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest
from tests.support.spatial_assignment_test_support import (
    I360_CONTEXT,
    MINI_RGB_CONTEXT,
    M3M_MULTISPECTRAL_CONTEXT,
    spatial_boundaries,
)

import ingestion.spatial.spatial_assignment as spatial_assignment_module
from ingestion.spatial import spatial_assignment_contract
from ingestion.spatial import spatial_assignment_payload


def test_spatial_assignment_exposes_only_assignment_apis() -> None:
    """Keep delegated geometry and payload helpers off the assignment owner surface."""

    assert spatial_assignment_module.__all__ == [
        "assign_points_to_block",
        "candidate_block_id_for_assignment",
    ]
    for name in {
        "build_footprint_assignment",
        "build_point_assignment",
        "AUTO_SORT_ASSIGNMENT_CONFIDENCES",
        "BlockPolygons",
        "Coordinate",
        "Mapping",
        "Sequence",
        "SpatialCaptureContext",
        "best_fit_suggestion",
        "build_best_fit_analysis",
        "build_block_assignment",
        "build_block_bounds",
        "build_review_assignment",
        "count_point_block_hits",
        "is_route_boundary",
        "is_weak_route_boundary_best_fit",
        "nearest_block_across_points",
        "ranked_block_counts",
        "split_takeoff_landing_outlier_counts",
        "valid_lon_lat_points",
    }:
        assert not hasattr(spatial_assignment_module, name)


def test_spatial_assignment_contract_owns_serialization_without_legacy_exports() -> None:
    """Keep the immutable contract and report projection out of decision builders."""

    assignment = spatial_assignment_contract.BlockAssignment(
        block_id=None,
        route_boundary_id="Route 1",
        assignment_confidence="needs_review",
        assignment_method="contract_test",
        point_count=4,
        block_counts={"H4": 1},
        route_boundary_counts={"Route 1": 2},
        unmatched_point_count=1,
        ignored_block_counts={"H5": 1},
        ignored_route_boundary_counts={"Route 2": 1},
        ignored_block_outlier_threshold_ratio=0.1,
        suggested_route_boundary_id="Route 1",
        nearest_block="H4",
        nearest_block_distance_m=1.23456,
        best_fit={"boundary": "H4"},
        boundary_fit={"coverage": 0.75},
        boundary_source="fixture.kml",
        reasons=("operator review required",),
    )

    payload = spatial_assignment_contract.block_assignment_payload(assignment)

    assert spatial_assignment_contract.__all__ == [
        "BlockAssignment",
        "block_assignment_payload",
    ]
    assert spatial_assignment_payload.__all__ == ["SpatialAssignmentEvidence"]
    assert "BlockAssignment" not in spatial_assignment_payload.__dict__
    assert not hasattr(assignment, "to_dict")
    assert payload["route_boundary_counts"] == {"Route 1": 2}
    assert payload["ignored_block_counts"] == {"H5": 1}
    assert payload["ignored_route_boundary_counts"] == {"Route 2": 1}
    assert payload["ignored_block_outlier_threshold_ratio"] == 0.1
    assert payload["nearest_block_distance_m"] == 1.235
    assert payload["best_fit"] == {"boundary": "H4"}
    assert payload["boundary_fit"] == {"coverage": 0.75}
    assert payload["reasons"] == ["operator review required"]

    source = Path("ingestion/sorting/single_block_source_grouping.py").read_text(
        encoding="utf-8"
    )
    policy_source = Path("ingestion/sorting/single_block_source_grouping_policy.py").read_text(
        encoding="utf-8"
    )
    assert "spatial_assignment_payload import BlockAssignment" not in source + policy_source
    assert "spatial_assignment_contract import" in policy_source
    assert "spatial_assignment_contract import" not in source
    assert not Path("ingestion/sorted_single_block_source_grouping.py").exists()


@pytest.mark.parametrize(
    "context", [None, I360_CONTEXT, MINI_RGB_CONTEXT, M3M_MULTISPECTRAL_CONTEXT]
)
def test_complete_assignment_preserves_input_evidence(context) -> None:
    """Keep caller points and typed boundary polygons unchanged across policy selection."""

    points = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8), (999.0, 0.5)]
    boundaries = spatial_boundaries({"H4": [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]]})
    original_points = deepcopy(points)
    original_boundaries = deepcopy(boundaries)
    result = spatial_assignment_module.assign_points_to_block(
        points, boundaries, capture_context=context, boundary_source="fixture-boundary"
    )
    assert result["point_count"] == 4
    assert result["boundary_source"] == "fixture-boundary"
    assert points == original_points
    assert boundaries == original_boundaries
    for retired in ("spatial_footprint_assignment.py", "spatial_point_assignment.py"):
        assert not Path("ingestion", retired).exists()
