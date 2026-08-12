"""Apply point-vote policy to spatial assignment evidence.

This owner handles ordinary polygon intersections and capture types that must resolve to one
block. Drone footprint-containment decisions live in
:mod:`map.ingestion.spatial_footprint_assignment`.
"""

from __future__ import annotations

from collections.abc import Mapping

from map.ingestion.spatial_assignment_payload import (
    build_block_assignment,
    build_review_assignment,
)
from map.ingestion.spatial_best_fit import (
    best_fit_suggestion,
    build_best_fit_analysis,
    is_weak_route_boundary_best_fit,
)
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_route_boundaries import is_route_boundary
from scripts.ihv_sorter.block_hit_summaries import ranked_block_counts


def build_point_assignment(
    block_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    boundary_fit: Mapping[str, object] | None,
    capture_context: SpatialCaptureContext,
) -> dict[str, object]:
    """Build an assignment from ranked point-in-polygon counts.

    Args:
        block_counts: Non-empty point hit counts retained after outlier filtering.
        ignored_block_counts: Endpoint outlier counts excluded from assignment policy.
        point_count: Total number of valid GPS points considered.
        unmatched_point_count: Valid points outside every applicable boundary.
        boundary_source: Optional KML/KMZ source path included in the payload.
        boundary_fit: Precomputed footprint evidence retained for review reports.
        capture_context: Capture-type policy used for strict single-block sources.

    Returns:
        A positive assignment for one clear block or strict single-block majority, otherwise
        a review assignment describing the ambiguous point evidence.
    """

    best_fit = build_best_fit_analysis(block_counts, point_count)
    ranked = ranked_block_counts(block_counts)
    top_block, top_count = ranked[0]
    suggested_block = best_fit_suggestion(best_fit, top_block)
    if is_weak_route_boundary_best_fit(best_fit, top_block):
        return build_review_assignment(
            assignment_method="weak_route_boundary_fit",
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            reason="route-boundary GPS fit is too weak for automated sorting",
            block_counts=block_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if len(ranked) > 1 and ranked[1][1] == top_count:
        return build_review_assignment(
            assignment_method="tied_gps_block_counts",
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            reason="GPS points tie across multiple block assignments",
            block_counts=block_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if (
        len(ranked) > 1
        and capture_context.requires_single_block()
        and top_count * 2 > point_count
    ):
        return build_block_assignment(
            block_id=top_block,
            point_count=point_count,
            block_counts=block_counts,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method=_single_block_majority_method(capture_context),
        )
    if len(ranked) > 1:
        return build_review_assignment(
            assignment_method="multi_block_gps_intersection",
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            reason="GPS points intersect multiple blocks",
            block_counts=block_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if is_route_boundary(top_block):
        return build_review_assignment(
            assignment_method="route_boundary_gps_intersection",
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            reason="UgCS route boundary spans multiple vineyard blocks",
            block_counts=block_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=top_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    return build_block_assignment(
        block_id=top_block,
        point_count=point_count,
        block_counts={top_block: top_count},
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        best_fit=best_fit,
        ignored_block_counts=ignored_block_counts,
        boundary_fit=boundary_fit,
    )


def _single_block_majority_method(context: SpatialCaptureContext) -> str:
    """Return the source-specific strict-majority assignment method label."""

    if str(context.asset_class or "") == "i360_row_video":
        return "i360_majority_gps_polygon_intersection"
    return "single_block_source_majority_gps_polygon_intersection"


__all__ = ["build_point_assignment"]
