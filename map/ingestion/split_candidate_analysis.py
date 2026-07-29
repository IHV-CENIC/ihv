"""Match and select ordered GPS points for split-candidate reports.

The report-facing detector owns eligibility, section limits, and payload
serialization. This module owns the spatial point matching and policy gates
that reduce raw ordered GPS evidence to actionable field-block points.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from scripts.ihv_sorter.kml_blocks import build_block_bounds, blocks_for_point

from map.ingestion.spatial_best_fit import preferred_point_boundary
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.spatial_route_boundaries import is_route_boundary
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
    """

    points: tuple[SplitCandidatePoint, ...]
    unmatched_point_count: int
    ambiguous_point_count: int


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
    block_polygons: BlockPolygons,
) -> SplitCandidatePointMatches:
    """Match ordered GPS evidence to preferred applicable boundaries.

    Args:
        evidence: Ordered sidecar or embedded GPS samples.
        block_polygons: Applicable field and route boundary polygons.

    Returns:
        Ordered preferred-boundary matches plus unmatched and ambiguous counts.
    """

    block_bounds = build_block_bounds(block_polygons)
    points: list[SplitCandidatePoint] = []
    unmatched_point_count = 0
    ambiguous_point_count = 0
    for index, item in enumerate(evidence):
        hits = blocks_for_point(
            item.point[0],
            item.point[1],
            block_polygons,
            block_bounds=block_bounds,
        )
        if not hits:
            unmatched_point_count += 1
            continue
        if len(hits) > 1:
            ambiguous_point_count += 1
        block_id = preferred_point_boundary(hits)
        if block_id is None:
            unmatched_point_count += 1
            continue
        points.append(
            SplitCandidatePoint(
                block_id=block_id,
                evidence_index=index,
                relative_path=item.relative_path,
                source=item.source,
            )
        )
    return SplitCandidatePointMatches(
        points=tuple(points),
        unmatched_point_count=unmatched_point_count,
        ambiguous_point_count=ambiguous_point_count,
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
    field_points = tuple(
        point for point in matches.points if not is_route_boundary(point.block_id)
    )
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
    if policy.dominant_field_block(block_counts, total_point_count) is not None:
        return None
    if any(count < policy.min_block_point_count for count in block_counts.values()):
        return None

    context_points = tuple(point for point in field_points if point.block_id in context_blocks)
    route_boundary_counts = Counter(
        point.block_id for point in matches.points if is_route_boundary(point.block_id)
    )
    return SplitCandidatePointAnalysis(
        matches=matches,
        field_points=field_points,
        split_points=split_points,
        context_points=context_points,
        raw_block_counts=dict(sorted(raw_block_counts.items())),
        block_counts=dict(sorted(block_counts.items())),
        context_blocks=context_blocks,
        route_boundary_counts=dict(sorted(route_boundary_counts.items())),
    )


__all__ = [
    "SplitCandidatePointAnalysis",
    "SplitCandidatePointMatches",
    "analyze_split_candidate_points",
    "match_split_candidate_points",
]
