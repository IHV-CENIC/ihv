"""Match and select ordered GPS points for split-candidate reports.

The report-facing detector owns eligibility, section limits, and payload
serialization. This module owns the spatial point matching and policy gates
that reduce raw ordered GPS evidence to actionable field-block points.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from scripts.ihv_sorter.block_polygon_lookup import build_block_bounds, blocks_for_point

from map.ingestion.spatial_best_fit import preferred_point_boundary
from map.ingestion.spatial_kml import (
    SpatialBoundaryPolygons,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from map.ingestion.split_candidate_evidence import GpsEvidence
from map.ingestion.split_candidate_policy import SplitCandidatePolicy
from map.ingestion.split_candidate_sections import SplitCandidatePoint


@dataclass(frozen=True)
class SplitCandidatePointMatches:
    """Spatial matches for one ordered GPS evidence sequence.

    Attributes:
        points: Ordered evidence points with their preferred field or route
            boundary.
        unmatched_point_count: Evidence points outside every applicable
            boundary.
        ambiguous_point_count: Evidence points intersecting multiple applicable
            boundaries before the preferred boundary is selected.
        route_boundary_counts: UgCS route hits excluded from field sections.
        route_boundary_point_count: Points matched only to a UgCS route envelope.
    """

    points: tuple[SplitCandidatePoint, ...]
    unmatched_point_count: int
    ambiguous_point_count: int
    route_boundary_counts: Mapping[str, int]
    route_boundary_point_count: int


@dataclass(frozen=True)
class SplitCandidatePointAnalysis:
    """Policy-approved point groups used to build one split-candidate payload.

    Attributes:
        matches: Original spatial matches and their match-quality counts.
        field_points: All matched field-block points after route removal.
        split_points: Field points retained as actionable split sections.
        context_points: Small home-point runs shared across split sections.
        raw_block_counts: Field counts before home-point context filtering.
        block_counts: Actionable field counts after context filtering.
        context_blocks: Field blocks treated as shared capture context.
        route_boundary_counts: Route-boundary counts excluded from split
            sections.
    """

    matches: SplitCandidatePointMatches
    field_points: tuple[SplitCandidatePoint, ...]
    split_points: tuple[SplitCandidatePoint, ...]
    context_points: tuple[SplitCandidatePoint, ...]
    raw_block_counts: Mapping[str, int]
    block_counts: Mapping[str, int]
    context_blocks: frozenset[str]
    route_boundary_counts: Mapping[str, int]


def match_split_candidate_points(
    evidence: Sequence[GpsEvidence],
    boundaries: SpatialBoundaryPolygons,
) -> SplitCandidatePointMatches:
    """Match ordered GPS evidence to preferred applicable boundaries.

    Args:
        evidence: Ordered sidecar or embedded GPS samples.
        boundaries: Applicable physical-block and UgCS route polygons.

    Returns:
        Ordered preferred-boundary matches plus unmatched and ambiguous counts.
    """

    block_bounds = build_block_bounds(boundaries.vineyard_blocks)
    route_bounds = build_block_bounds(boundaries.ugcs_route_boundaries)
    points: list[SplitCandidatePoint] = []
    unmatched_point_count = 0
    ambiguous_point_count = 0
    route_boundary_counts: Counter[str] = Counter()
    route_boundary_point_count = 0
    for index, item in enumerate(evidence):
        field_hits = blocks_for_point(
            item.point[0],
            item.point[1],
            boundaries.vineyard_blocks,
            block_bounds=block_bounds,
        )
        route_hits = blocks_for_point(
            item.point[0],
            item.point[1],
            boundaries.ugcs_route_boundaries,
            block_bounds=route_bounds,
        )
        if not field_hits and not route_hits:
            unmatched_point_count += 1
            continue
        if len(field_hits) + len(route_hits) > 1:
            ambiguous_point_count += 1
        preferred = preferred_point_boundary(field_hits, route_hits)
        if preferred is None:
            unmatched_point_count += 1
            continue
        boundary_type, boundary_id = preferred
        if boundary_type != VINEYARD_BLOCK_BOUNDARY_TYPE:
            route_boundary_counts[boundary_id] += 1
            route_boundary_point_count += 1
            continue
        points.append(
            SplitCandidatePoint(
                block_id=boundary_id,
                evidence_index=index,
                relative_path=item.relative_path,
                source=item.source,
                point=item.point,
            )
        )
    return SplitCandidatePointMatches(
        points=tuple(points),
        unmatched_point_count=unmatched_point_count,
        ambiguous_point_count=ambiguous_point_count,
        route_boundary_counts=dict(sorted(route_boundary_counts.items())),
        route_boundary_point_count=route_boundary_point_count,
    )


def analyze_split_candidate_points(
    matches: SplitCandidatePointMatches,
    *,
    total_point_count: int,
    policy: SplitCandidatePolicy,
) -> SplitCandidatePointAnalysis | None:
    """Apply route, context, dominance, and minimum-count split gates.

    Args:
        matches: Ordered preferred-boundary point matches.
        total_point_count: Total ordered GPS evidence count, including
            unmatched samples.
        policy: Split-candidate thresholds and home-point context rules.

    Returns:
        Typed actionable point groups, or ``None`` when the evidence does not
        represent at least two sufficiently supported field blocks.
    """

    if total_point_count <= 0 or len(matches.points) < 2:
        return None
    field_points = matches.points
    if len(field_points) < 2:
        return None
    raw_block_counts = Counter(point.block_id for point in field_points)
    context_blocks = frozenset(
        policy.context_outlier_blocks(raw_block_counts, len(field_points))
    )
    split_points = tuple(
        point for point in field_points if point.block_id not in context_blocks
    )
    if len(split_points) < 2:
        return None
    block_counts = Counter(point.block_id for point in split_points)
    if len(block_counts) < 2:
        return None
    if any(count < policy.min_block_point_count for count in block_counts.values()):
        return None

    context_points = tuple(point for point in field_points if point.block_id in context_blocks)
    return SplitCandidatePointAnalysis(
        matches=matches,
        field_points=field_points,
        split_points=split_points,
        context_points=context_points,
        raw_block_counts=dict(sorted(raw_block_counts.items())),
        block_counts=dict(sorted(block_counts.items())),
        context_blocks=context_blocks,
        route_boundary_counts=matches.route_boundary_counts,
    )


__all__ = [
    "SplitCandidatePointAnalysis",
    "SplitCandidatePointMatches",
    "analyze_split_candidate_points",
    "match_split_candidate_points",
]
