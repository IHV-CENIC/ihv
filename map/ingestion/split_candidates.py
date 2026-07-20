"""Report-level split-candidate detection for multi-block GPS sets."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.ihv_sorter.kml_blocks import build_block_bounds, blocks_for_point

from map.ingestion.split_candidate_evidence import (
    capture_groups_by_evidence_index,
    ordered_gps_evidence,
)
from map.ingestion.split_candidate_policy import SplitCandidatePolicy
from map.ingestion.split_candidate_sections import (
    SplitCandidatePoint,
    block_sections,
    revisited_point_count,
    shared_context_payload,
)
from map.ingestion.spatial_best_fit import preferred_point_boundary
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.spatial_route_boundaries import is_route_boundary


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
    if _is_i360_capture(context):
        return None
    assignment_polygons = context.applicable_polygons(block_polygons)
    if not assignment_polygons:
        return None
    evidence = ordered_gps_evidence(files)
    if not evidence:
        return None
    block_bounds = build_block_bounds(assignment_polygons)
    matched_points: list[SplitCandidatePoint] = []
    unmatched_point_count = 0
    ambiguous_point_count = 0
    for index, item in enumerate(evidence):
        hits = blocks_for_point(
            item.point[0],
            item.point[1],
            assignment_polygons,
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
        matched_points.append(
            SplitCandidatePoint(
                block_id=block_id,
                evidence_index=index,
                relative_path=item.relative_path,
                source=item.source,
            )
        )
    if len(matched_points) < 2:
        return None

    candidate_points = [
        item for item in matched_points if not is_route_boundary(item.block_id)
    ]
    if len(candidate_points) < 2:
        return None
    raw_block_counts = Counter(item.block_id for item in candidate_points)
    context_blocks = settings.context_outlier_blocks(
        raw_block_counts,
        len(candidate_points),
    )
    split_points = [item for item in candidate_points if item.block_id not in context_blocks]
    if len(split_points) < 2:
        return None
    block_counts = Counter(item.block_id for item in split_points)
    if len(block_counts) < 2:
        return None
    if settings.dominant_field_block(block_counts, len(evidence)) is not None:
        return None
    if any(count < settings.min_block_point_count for count in block_counts.values()):
        return None

    capture_groups = capture_groups_by_evidence_index(files, len(evidence))
    sections = block_sections(split_points, len(evidence), capture_groups)
    if len(sections) < 2:
        return None
    if len(sections) > settings.max_split_section_count:
        return None
    overlap_count = revisited_point_count(sections)
    overlap_ratio = overlap_count / len(split_points)
    if overlap_ratio > settings.max_overlap_ratio:
        return None

    blocks = sorted(block_counts)
    context_points = [item for item in candidate_points if item.block_id in context_blocks]
    shared_context = shared_context_payload(context_points, capture_groups)
    route_boundary_counts = Counter(
        item.block_id for item in matched_points if is_route_boundary(item.block_id)
    )
    sidecar_file_count = sum(1 for item in files if str(item.get("role") or "") == "sidecar")
    return {
        "action": "split_block",
        "block_counts": dict(sorted(block_counts.items())),
        "blocks": blocks,
        "candidate": True,
        "context_block_counts": dict(
            sorted((block, raw_block_counts[block]) for block in context_blocks)
        ),
        "context_outlier_blocks": sorted(context_blocks),
        "context_outlier_min_points": settings.context_outlier_min_points,
        "context_outlier_ratio": settings.context_outlier_ratio,
        "duplicated_sidecar_file_count": sidecar_file_count,
        "max_overlap_ratio": settings.max_overlap_ratio,
        "message": _candidate_message(block_counts, len(split_points), sections),
        "min_block_point_count": settings.min_block_point_count,
        "overlap_point_count": overlap_count,
        "overlap_ratio": round(overlap_ratio, 4),
        "point_count": len(evidence),
        "matched_point_count": len(split_points),
        "field_point_count": len(candidate_points),
        "route_boundary_block_counts": dict(sorted(route_boundary_counts.items())),
        "route_boundary_point_count": len(matched_points) - len(candidate_points),
        "shared_context": shared_context,
        "shared_context_point_count": int(shared_context.get("point_count") or 0),
        "sidecar_file_count": sidecar_file_count,
        "unmatched_point_count": unmatched_point_count,
        "ambiguous_point_count": ambiguous_point_count,
        "section_count": len(sections),
        "sections": sections,
    }


def _is_multi_block_review(spatial_assignment: Mapping[str, Any] | None) -> bool:
    """Return whether an assignment payload represents multi-block review evidence."""

    if not isinstance(spatial_assignment, Mapping):
        return False
    if spatial_assignment.get("block_id"):
        return False
    method = str(spatial_assignment.get("assignment_method") or "")
    if method not in {"multi_block_gps_intersection", "tied_gps_block_counts"}:
        return False
    block_counts = spatial_assignment.get("block_counts")
    if not isinstance(block_counts, Mapping):
        return False
    positive_blocks = [
        block
        for block, count in block_counts.items()
        if str(block).strip() and _positive_int(count) > 0
    ]
    return len(positive_blocks) >= 2


def _is_i360_capture(context: SpatialCaptureContext) -> bool:
    """Return whether the canonical I360 source should never generate split candidates."""

    return str(context.source or "").strip().lower() == "i360"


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
        f"{len(sections)} contiguous block sections suitable for split review: "
        f"{block_text}"
    )


def _positive_int(value: Any) -> int:
    """Return a positive integer from a payload value, or zero."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _percent(count: int, total: int) -> float:
    """Return a one-decimal percentage, guarding empty totals."""

    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


__all__ = ["build_split_candidate"]
