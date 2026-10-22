"""Apply point-vote policy to spatial assignment evidence.

This owner handles ordinary polygon intersections and capture types that must resolve to one
block. Drone footprint-containment decisions live in
:mod:`ingestion.spatial_footprint_assignment`.
"""

from __future__ import annotations

from functools import partial

from ingestion.spatial_assignment_payload import SpatialAssignmentEvidence
from ingestion.spatial_best_fit import best_fit_block_suggestion, build_best_fit_analysis
from ingestion.spatial_capture_context import SpatialCaptureContext
from ingestion.sorter.block_hit_summaries import ranked_block_counts


def build_point_assignment(
    evidence: SpatialAssignmentEvidence, *, capture_context: SpatialCaptureContext
) -> dict[str, object]:
    """Build point-vote output from one capture's shared evidence.

    Args:
        evidence: Counts, source, outliers, and footprint evidence for this capture.
        capture_context: Capture policy used for strict single-block sources.

    Returns:
        A positive output for a clear block or strict majority, otherwise review output.
    """
    best_fit = build_best_fit_analysis(
        evidence.block_counts, evidence.route_boundary_counts, evidence.point_count
    )
    review_assignment = partial(evidence.review, best_fit=best_fit)
    ranked = ranked_block_counts(evidence.block_counts)
    if not ranked:
        route_ranked = ranked_block_counts(evidence.route_boundary_counts)
        top_route = route_ranked[0][0]
        return review_assignment(
            assignment_method="route_boundary_gps_intersection",
            reason="UgCS route boundary spans multiple vineyard blocks",
            suggested_route_boundary_id=top_route,
        )
    top_block, top_count = ranked[0]
    suggested_block = best_fit_block_suggestion(best_fit, top_block)
    if best_fit and best_fit.get("route_boundary_id"):
        return review_assignment(
            assignment_method="route_boundary_dominates_field_hits",
            reason="UgCS route evidence dominates sparse vineyard-block hits",
            suggested_block_id=suggested_block,
            suggested_route_boundary_id=str(best_fit.get("route_boundary_id") or ""),
        )
    if len(ranked) > 1 and ranked[1][1] == top_count:
        return review_assignment(
            assignment_method="tied_gps_block_counts",
            reason="GPS points tie across multiple block assignments",
            suggested_block_id=suggested_block,
        )
    if (
        len(ranked) > 1
        and capture_context.requires_single_block()
        and (top_count * 2 > evidence.point_count)
    ):
        return evidence.block(
            block_id=top_block,
            best_fit=best_fit,
            assignment_method=_single_block_majority_method(capture_context),
        )
    if len(ranked) > 1:
        return review_assignment(
            assignment_method="multi_block_gps_intersection",
            reason="GPS points intersect multiple blocks",
            suggested_block_id=suggested_block,
        )
    return evidence.block(
        block_id=top_block, block_counts={top_block: top_count}, best_fit=best_fit
    )


def _single_block_majority_method(context: SpatialCaptureContext) -> str:
    """Return the source-specific strict-majority assignment method label."""
    if str(context.asset_class or "") == "i360_row_video":
        return "i360_majority_gps_polygon_intersection"
    return "single_block_source_majority_gps_polygon_intersection"


__all__ = ["build_point_assignment"]
