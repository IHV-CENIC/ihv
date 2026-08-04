"""Report-level split-candidate detection for multi-block GPS sets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.split_candidate_analysis import (
    analyze_split_candidate_points,
    match_split_candidate_points,
)
from map.ingestion.split_candidate_evidence import (
    capture_groups_by_evidence_index,
    ordered_gps_evidence,
)
from map.ingestion.split_candidate_policy import SplitCandidatePolicy
from map.ingestion.split_candidate_sections import (
    block_sections,
    revisited_point_count,
    shared_context_payload,
)
from map.ingestion.spatial_boundary_fit import (
    boundary_match_by_id,
    build_boundary_fit_analysis,
)
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.spatial_route_boundaries import is_route_boundary
from map.ingestion.value_helpers import (
    percentage_or_zero as _percent,
    positive_int_or_zero as _positive_int,
)


def build_split_candidate(
    files: Sequence[Mapping[str, Any]],
    *,
    block_polygons: BlockPolygons | None,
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
        block_polygons: Boundary polygons used to match ordered GPS points.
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

    if block_polygons is None or not _is_multi_block_review(spatial_assignment):
        return None
    settings = policy or SplitCandidatePolicy()
    context = capture_context or SpatialCaptureContext()
    if context.requires_single_block():
        return None
    boundary_candidate = _nonadjacent_boundary_candidate(spatial_assignment)
    assignment_polygons = context.applicable_polygons(block_polygons)
    if not assignment_polygons:
        return boundary_candidate
    evidence = ordered_gps_evidence(files)
    if not evidence:
        return boundary_candidate
    matches = match_split_candidate_points(evidence, assignment_polygons)
    analysis = analyze_split_candidate_points(
        matches,
        total_point_count=len(evidence),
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

    sections = _with_route_footprints(
        sections,
        evidence,
        assignment_polygons,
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
        "route_boundary_block_counts": dict(analysis.route_boundary_counts),
        "route_boundary_point_count": len(matches.points) - len(analysis.field_points),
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
        if (
            str(block).strip()
            and _positive_int(count) > 0
            and not is_route_boundary(str(block))
        )
    ]
    if len(positive_blocks) >= 2:
        return True
    fit = spatial_assignment.get("boundary_fit")
    if not isinstance(fit, Mapping):
        return False
    components = fit.get("contained_field_block_components")
    return isinstance(components, Sequence) and len(components) > 1


def _with_route_footprints(
    sections: Sequence[Mapping[str, Any]],
    evidence: Sequence[Any],
    block_polygons: BlockPolygons,
) -> list[dict[str, Any]]:
    """Attach per-section footprint containment evidence.

    Ordered block labels identify a possible media boundary.  They are not
    sufficient to authorize a file split: each section receives an independent
    footprint analysis so later planning can require complete containment or a
    proven time-adjacent combination for a partial route.
    """

    points_by_index = {index: item.point for index, item in enumerate(evidence)}
    enriched: list[dict[str, Any]] = []
    for section_index, raw_section in enumerate(sections):
        section = dict(raw_section)
        block_id = str(section.get("block_id") or "")
        anchor_start = int(section.get("start_index", 0))
        anchor_end = int(section.get("end_index", -1))
        if section_index == 0:
            start = 0
        else:
            previous_end = int(sections[section_index - 1].get("end_index", anchor_start))
            start = (previous_end + anchor_start) // 2 + 1
        if section_index == len(sections) - 1:
            end = len(evidence) - 1
        else:
            next_start = int(sections[section_index + 1].get("start_index", anchor_end))
            end = (anchor_end + next_start) // 2
        points = [
            points_by_index[index]
            for index in range(start, end + 1)
            if index in points_by_index
        ]
        polygons = block_polygons.get(block_id)
        fit = build_boundary_fit_analysis(points, {block_id: polygons}) if polygons else None
        match = boundary_match_by_id(fit, block_id)
        section["route_footprint"] = {
            "block_id": block_id,
            "coverage_percent": (
                float(match.get("coverage_percent") or 0.0) if match else 0.0
            ),
            "footprint_point_count": int(_mapping(fit).get("footprint_point_count") or 0),
            "footprint_segment_count": int(_mapping(fit).get("footprint_segment_count") or 0),
            "method": "ordered_section_gps_footprint",
            "route_end_index": end,
            "route_start_index": start,
            "status": (
                "contained"
                if match and match.get("contained")
                else "partial"
                if match
                else "insufficient_footprint"
            ),
            "target_boundary_contained": bool(match and match.get("contained")),
        }
        enriched.append(section)
    return enriched


def _nonadjacent_boundary_candidate(
    spatial_assignment: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a split marker for disconnected fully contained field blocks."""

    if not isinstance(spatial_assignment, Mapping):
        return None
    fit = spatial_assignment.get("boundary_fit")
    if not isinstance(fit, Mapping):
        return None
    raw_components = fit.get("contained_field_block_components")
    if not isinstance(raw_components, Sequence) or isinstance(raw_components, str):
        return None
    components = [
        [str(block) for block in component if str(block).strip()]
        for component in raw_components
        if isinstance(component, Sequence) and not isinstance(component, str)
    ]
    components = [component for component in components if component]
    if len(components) <= 1:
        return None
    blocks = sorted({block for component in components for block in component})
    return {
        "action": "split_block",
        "candidate": True,
        "boundary_fit_only": True,
        "blocks": blocks,
        "block_components": components,
        "section_count": 0,
        "sections": [],
        "message": (
            "GPS footprint fully contains physically nonadjacent field blocks; "
            f"split review required: {', '.join(blocks)}"
        ),
    }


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


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return mapping values without leaking mutable fallback state."""

    return value if isinstance(value, Mapping) else {}


__all__ = ["build_split_candidate"]
