"""Tests for direct split-candidate point matching and policy analysis."""

from __future__ import annotations

from map.ingestion import split_candidate_analysis, split_candidate_routes, split_candidates
from map.ingestion.split_candidate_analysis import (
    SplitCandidatePointMatches,
    analyze_split_candidate_points,
    match_split_candidate_points,
)
from map.ingestion.split_candidate_evidence import GpsEvidence
from map.ingestion.split_candidate_policy import SplitCandidatePolicy
from map.ingestion.split_candidate_sections import SplitCandidatePoint
from map.ingestion.spatial_kml import SpatialBoundaryPolygons


def test_match_split_candidate_points_prefers_fields_and_counts_match_quality() -> None:
    """Prefer fields while retaining route-only and unmatched evidence counts."""

    matches = match_split_candidate_points(
        (
            GpsEvidence((-122.4001, 38.5001), "field.SRT", "sidecar_gps"),
            GpsEvidence((-122.4201, 38.5001), "route.SRT", "sidecar_gps"),
            GpsEvidence((0.0, 0.0), "outside.SRT", "sidecar_gps"),
        ),
        SpatialBoundaryPolygons(
            vineyard_blocks={
                "H4": [
                    [
                        (-122.41, 38.49),
                        (-122.39, 38.49),
                        (-122.39, 38.51),
                        (-122.41, 38.51),
                    ]
                ],
            },
            ugcs_route_boundaries={
                "Big 1/Still boundary": [
                    [
                        (-122.46, 38.48),
                        (-122.38, 38.48),
                        (-122.38, 38.52),
                        (-122.46, 38.52),
                    ]
                ],
            },
        ),
    )

    assert [point.block_id for point in matches.points] == ["H4"]
    assert matches.ambiguous_point_count == 1
    assert matches.unmatched_point_count == 1
    assert matches.route_boundary_counts == {"Big 1/Still boundary": 1}
    assert matches.route_boundary_point_count == 1


def test_analyze_split_candidate_points_separates_route_and_home_context() -> None:
    """The direct analysis owner should expose actionable, route, and context groups."""

    matches = SplitCandidatePointMatches(
        points=tuple(
            SplitCandidatePoint(block_id, index, f"{index}.jpg", "embedded_gps")
            for index, block_id in enumerate(("G", "G", "H2", "N", "N"))
        ),
        unmatched_point_count=2,
        ambiguous_point_count=1,
        route_boundary_counts={"Big 1/Still boundary": 1},
        route_boundary_point_count=1,
    )

    analysis = analyze_split_candidate_points(
        matches,
        total_point_count=8,
        policy=SplitCandidatePolicy(),
    )

    assert analysis is not None
    assert analysis.block_counts == {"G": 2, "N": 2}
    assert analysis.raw_block_counts == {"G": 2, "H2": 1, "N": 2}
    assert analysis.context_blocks == frozenset({"H2"})
    assert [point.block_id for point in analysis.context_points] == ["H2"]
    assert analysis.route_boundary_counts == {"Big 1/Still boundary": 1}


def test_split_candidate_orchestrator_uses_direct_spatial_evidence_owners() -> None:
    """Keep boundary traversal and route footprints on their direct owners."""

    assert "blocks_for_point" not in split_candidates.__dict__
    assert "build_block_bounds" not in split_candidates.__dict__
    assert "preferred_point_boundary" not in split_candidates.__dict__
    assert "build_boundary_fit_analysis" not in split_candidates.__dict__
    assert split_candidate_analysis.__all__ == [
        "SplitCandidatePointAnalysis",
        "SplitCandidatePointMatches",
        "analyze_split_candidate_points",
        "match_split_candidate_points",
    ]
    assert split_candidate_routes.__all__ == [
        "attach_route_footprints",
        "nonadjacent_boundary_candidate",
    ]
