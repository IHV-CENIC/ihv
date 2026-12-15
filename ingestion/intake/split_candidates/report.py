"""Build complete split-candidate reports from ordered spatial evidence.

Own eligibility, private point matching and policy analysis, section admission,
and report assembly. Shared geometry, evidence extraction, section calculations,
route footprints and policy thresholds retain independent contracts."""

from __future__ import annotations
from collections.abc import Mapping, Sequence
from typing import Any
from ingestion.intake.split_candidates.evidence import (
    capture_groups_by_evidence_index,
    ordered_gps_evidence,
    GpsEvidence,
)
from ingestion.contracts.split_candidate_policy import SplitCandidatePolicy
from ingestion.intake.split_candidates import routes as _routes
from ingestion.intake.split_candidates.sections import (
    block_sections,
    revisited_point_count,
    shared_context_payload,
    SplitCandidatePoint,
)
from ingestion.spatial.spatial_capture_context import SpatialCaptureContext
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons, VINEYARD_BLOCK_BOUNDARY_TYPE
from common.values.numeric_values import (
    percentage_or_zero as _percent,
    positive_int_or_zero as _positive_int,
)
from common.io.json_helpers import mapping_or_empty as _mapping
from collections import Counter
from dataclasses import dataclass
from ingestion.spatial.block_polygon_lookup import (
    build_block_bounds as _build_block_bounds,
    blocks_for_point as _blocks_for_point,
)
from ingestion.spatial.spatial_best_fit import (
    preferred_point_boundary as _preferred_point_boundary,
)


def build_split_candidate(
    files: Sequence[Mapping[str, Any]],
    *,
    spatial_boundaries: SpatialBoundaryPolygons | None,
    spatial_assignment: Mapping[str, Any] | None,
    capture_context: SpatialCaptureContext | None = None,
    policy: SplitCandidatePolicy | None = None,
) -> dict[str, Any] | None:
    """Detect whether a mixed-block GPS set looks like splitable route sections.

    The detector is intentionally report-level only. It explains when ordered GPS evidence
    looks like contiguous sections that an operator may approve via the existing split-block
    review path; it does not change copy/delete behavior by itself.

    Args:
        files: Serialized file records with sidecar or embedded GPS metadata.
        spatial_boundaries: Separately typed boundaries used to match ordered GPS points.
        spatial_assignment: Serialized assignment payload; only multi-block
            review assignments are eligible.
        capture_context: Optional capture metadata used to scope route
            boundaries.
        policy: Optional split-candidate thresholds. Defaults preserve the
            production review heuristics.

    Returns:
        A serialized split-candidate payload when the set is suitable for
        operator split review, otherwise ``None``.
    """

    if spatial_boundaries is None or not _is_multi_block_review(spatial_assignment):
        return None
    settings = policy or SplitCandidatePolicy()
    context = capture_context or SpatialCaptureContext()
    if context.requires_single_block():
        return None
    boundary_candidate = _routes.nonadjacent_boundary_candidate(spatial_assignment)
    assignment_boundaries = context.applicable_boundaries(spatial_boundaries)
    if not assignment_boundaries.vineyard_blocks:
        return boundary_candidate
    evidence = ordered_gps_evidence(files)
    if not evidence:
        return boundary_candidate
    matches = _match_split_candidate_points(evidence, assignment_boundaries)
    analysis = _analyze_split_candidate_points(
        matches,
        policy=settings,
    )
    if analysis is None:
        return boundary_candidate

    capture_groups = capture_groups_by_evidence_index(files, len(evidence))
    sections = block_sections(analysis.split_points, len(evidence), capture_groups)
    if len(sections) < 2:
        return boundary_candidate
    if len(sections) > settings.max_split_section_count:
        return boundary_candidate
    overlap_count = revisited_point_count(sections)
    overlap_ratio = overlap_count / len(analysis.split_points)
    if overlap_ratio > settings.max_overlap_ratio:
        return boundary_candidate

    sections = _routes.attach_route_footprints(
        sections,
        evidence,
        assignment_boundaries.vineyard_blocks,
    )
    section_blocks = [str(section.get("block_id") or "") for section in sections]
    one_section_per_block = len(section_blocks) == len(set(section_blocks))
    route_boundary_verified = one_section_per_block and all(
        bool(_mapping(section.get("route_footprint")).get("target_boundary_contained"))
        for section in sections
    )
    requires_adjacent_context = sorted(
        {
            str(section.get("block_id") or "")
            for section in sections
            if not _mapping(section.get("route_footprint")).get("target_boundary_contained")
        }
    )

    blocks = sorted(analysis.block_counts)
    shared_context = shared_context_payload(analysis.context_points, capture_groups)
    sidecar_file_count = sum(1 for item in files if str(item.get("role") or "") == "sidecar")
    return {
        "action": "split_block",
        "block_counts": dict(analysis.block_counts),
        "blocks": blocks,
        "candidate": route_boundary_verified,
        "context_block_counts": dict(
            sorted(
                (block, analysis.raw_block_counts[block]) for block in analysis.context_blocks
            )
        ),
        "context_outlier_blocks": sorted(analysis.context_blocks),
        "context_outlier_min_points": settings.context_outlier_min_points,
        "context_outlier_ratio": settings.context_outlier_ratio,
        "duplicated_sidecar_file_count": sidecar_file_count,
        "max_overlap_ratio": settings.max_overlap_ratio,
        "message": _candidate_message(
            analysis.block_counts,
            len(analysis.split_points),
            sections,
        ),
        "min_block_point_count": settings.min_block_point_count,
        "overlap_point_count": overlap_count,
        "overlap_ratio": round(overlap_ratio, 4),
        "point_count": len(evidence),
        "matched_point_count": len(analysis.split_points),
        "field_point_count": len(analysis.field_points),
        "route_boundary_counts": dict(matches.route_boundary_counts),
        "route_boundary_point_count": matches.route_boundary_point_count,
        "route_boundary_verified": route_boundary_verified,
        "requires_adjacent_set_context_blocks": requires_adjacent_context,
        "one_section_per_block": one_section_per_block,
        "potential_candidate": True,
        "shared_context": shared_context,
        "shared_context_point_count": int(shared_context.get("point_count") or 0),
        "sidecar_file_count": sidecar_file_count,
        "unmatched_point_count": matches.unmatched_point_count,
        "ambiguous_point_count": matches.ambiguous_point_count,
        "section_count": len(sections),
        "sections": sections,
    }


def _is_multi_block_review(spatial_assignment: Mapping[str, Any] | None) -> bool:
    """Return whether assignment evidence may contain distinct field routes.

    A footprint can fully contain its ordinary target while also carrying a
    separate partial route.  Such a set still needs ordered-route analysis even
    though containment produced a high-confidence primary assignment.
    """

    if not isinstance(spatial_assignment, Mapping):
        return False
    method = str(spatial_assignment.get("assignment_method") or "")
    if method not in {
        "gps_footprint_contains_field_block",
        "multi_block_boundary_containment",
        "multi_block_gps_intersection",
        "tied_gps_block_counts",
    }:
        return False
    block_counts = spatial_assignment.get("block_counts")
    if not isinstance(block_counts, Mapping):
        return False
    positive_blocks = [
        block
        for block, count in block_counts.items()
        if (str(block).strip() and _positive_int(count) > 0)
    ]
    if len(positive_blocks) >= 2:
        return True
    fit = spatial_assignment.get("boundary_fit")
    if not isinstance(fit, Mapping):
        return False
    components = fit.get("contained_field_block_components")
    return isinstance(components, Sequence) and len(components) > 1


def _candidate_message(
    block_counts: Mapping[str, int],
    matched_point_count: int,
    sections: Sequence[Mapping[str, Any]],
) -> str:
    """Return the operator-facing explanation for a split-candidate payload."""

    block_text = "; ".join(
        f"{block}: {count}/{matched_point_count} ({_percent(count, matched_point_count)}%)"
        for block, count in sorted(block_counts.items())
    )
    return (
        "ordered GPS evidence forms "
        f"{len(sections)} distinct block-route sections requiring footprint review: "
        f"{block_text}"
    )


@dataclass(frozen=True)
class _SplitCandidatePointMatches:
    """Spatial matches for one ordered GPS evidence sequence.

    Attributes:
        points: Ordered evidence points with their preferred field boundary.
            Route-only matches remain in the separate route counts.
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
class _SplitCandidatePointAnalysis:
    """Policy-approved point groups used to build one split-candidate payload.

    Attributes:
        field_points: All matched field-block points after route removal.
        split_points: Field points retained as actionable split sections.
        context_points: Small home-point runs shared across split sections.
        raw_block_counts: Field counts before home-point context filtering.
        block_counts: Actionable field counts after context filtering.
        context_blocks: Field blocks treated as shared capture context.
    """

    field_points: tuple[SplitCandidatePoint, ...]
    split_points: tuple[SplitCandidatePoint, ...]
    context_points: tuple[SplitCandidatePoint, ...]
    raw_block_counts: Mapping[str, int]
    block_counts: Mapping[str, int]
    context_blocks: frozenset[str]


def _match_split_candidate_points(
    evidence: Sequence[GpsEvidence],
    boundaries: SpatialBoundaryPolygons,
) -> _SplitCandidatePointMatches:
    """Match ordered GPS evidence to preferred applicable boundaries.

    Args:
        evidence: Ordered sidecar or embedded GPS samples.
        boundaries: Applicable physical-block and UgCS route polygons.

    Returns:
        Ordered preferred-boundary matches plus unmatched and ambiguous counts.
    """

    block_bounds = _build_block_bounds(boundaries.vineyard_blocks)
    route_bounds = _build_block_bounds(boundaries.ugcs_route_boundaries)
    points: list[SplitCandidatePoint] = []
    unmatched_point_count = 0
    ambiguous_point_count = 0
    route_boundary_counts: Counter[str] = Counter()
    route_boundary_point_count = 0
    for index, item in enumerate(evidence):
        field_hits = _blocks_for_point(
            item.point[0],
            item.point[1],
            boundaries.vineyard_blocks,
            block_bounds=block_bounds,
        )
        route_hits = _blocks_for_point(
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
        preferred = _preferred_point_boundary(field_hits, route_hits)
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
    return _SplitCandidatePointMatches(
        points=tuple(points),
        unmatched_point_count=unmatched_point_count,
        ambiguous_point_count=ambiguous_point_count,
        route_boundary_counts=dict(sorted(route_boundary_counts.items())),
        route_boundary_point_count=route_boundary_point_count,
    )


def _analyze_split_candidate_points(
    matches: _SplitCandidatePointMatches,
    *,
    policy: SplitCandidatePolicy,
) -> _SplitCandidatePointAnalysis | None:
    """Apply context filtering and minimum field-support gates.

    Args:
        matches: Ordered preferred-boundary point matches.
        policy: Split-candidate thresholds and home-point context rules.

    Returns:
        Typed actionable point groups, or ``None`` when the evidence does not
        represent at least two sufficiently supported field blocks.
    """

    if len(matches.points) < 2:
        return None
    field_points = matches.points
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
    return _SplitCandidatePointAnalysis(
        field_points=field_points,
        split_points=split_points,
        context_points=context_points,
        raw_block_counts=dict(sorted(raw_block_counts.items())),
        block_counts=dict(sorted(block_counts.items())),
        context_blocks=context_blocks,
    )


__all__ = ["build_split_candidate"]
