"""Build spatial-assignment decision payloads for map-ingestion reports.

The immutable decision contract and stable optional-field serialization belong to
``spatial_assignment_contract``.
"""

from __future__ import annotations

from collections.abc import Mapping

from map.ingestion.spatial_assignment_contract import (
    BlockAssignment as _BlockAssignment,
    block_assignment_payload as _block_assignment_payload,
)
from map.ingestion.spatial_assignment_outliers import TAKEOFF_LANDING_OUTLIER_RATIO
from map.ingestion.spatial_route_boundaries import is_route_boundary
from scripts.ihv_sorter.block_hit_summaries import ordered_block_count_payload


def build_review_assignment(
    *,
    assignment_method: str,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    reason: str,
    block_counts: Mapping[str, int] | None = None,
    ignored_block_counts: Mapping[str, int] | None = None,
    suggested_block_id: str | None = None,
    nearest_block: tuple[str, float] | None = None,
    best_fit: Mapping[str, object] | None = None,
    boundary_fit: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Build a common needs-review payload for GPS assignment branches.

    Args:
        assignment_method: Stable method label for the review branch.
        point_count: Number of valid GPS points considered.
        unmatched_point_count: Number of valid points outside every boundary.
        boundary_source: Optional boundary KML/KMZ source path.
        reason: Operator-facing reason explaining why auto-routing is blocked.
        block_counts: Optional per-block hit counts from polygon matching.
        ignored_block_counts: Optional outlier block hit counts excluded from
            the assignment calculation.
        suggested_block_id: Optional block to show as an operator hint.
        nearest_block: Optional nearest block and distance for outside-polygon GPS.
        best_fit: Optional report-only best-fit evidence for the assignment.
        boundary_fit: Optional GPS-footprint containment evidence.

    Returns:
        JSON-compatible assignment payload for review queues and reports.
    """
    nearest_block_id = nearest_block[0] if nearest_block is not None else None
    nearest_block_distance = nearest_block[1] if nearest_block is not None else None
    review_suggestion = suggested_block_id or nearest_block_id
    field_counts, route_counts = _split_boundary_counts(block_counts or {})
    ignored_field_counts, ignored_route_counts = _split_boundary_counts(
        ignored_block_counts or {}
    )
    suggested_route_boundary_id = (
        review_suggestion
        if review_suggestion and is_route_boundary(review_suggestion)
        else None
    )
    if suggested_route_boundary_id is not None:
        review_suggestion = None
    return _block_assignment_payload(
        _BlockAssignment(
            block_id=None,
            route_boundary_id=None,
            assignment_confidence="needs_review",
            assignment_method=assignment_method,
            point_count=point_count,
            block_counts=field_counts,
            route_boundary_counts=route_counts,
            unmatched_point_count=unmatched_point_count,
            ignored_block_counts=ignored_field_counts,
            ignored_route_boundary_counts=ignored_route_counts,
            ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
            suggested_block_id=review_suggestion,
            suggested_route_boundary_id=suggested_route_boundary_id,
            nearest_block=nearest_block_id,
            nearest_block_distance_m=nearest_block_distance,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
            boundary_source=boundary_source,
            reasons=(reason,),
        )
    )


def build_block_assignment(
    *,
    block_id: str,
    point_count: int,
    block_counts: Mapping[str, int],
    unmatched_point_count: int,
    boundary_source: str | None,
    best_fit: Mapping[str, object] | None,
    ignored_block_counts: Mapping[str, int] | None,
    boundary_fit: Mapping[str, object] | None = None,
    assignment_method: str = "gps_polygon_intersection",
    assignment_confidence: str | None = None,
) -> dict[str, object]:
    """Build a high- or medium-confidence assignment payload.

    Args:
        block_id: Winning block or route-boundary identifier.
        point_count: Number of valid GPS points considered.
        block_counts: Ordered block hit counts retained for the assignment.
        unmatched_point_count: Number of valid points outside every boundary.
        boundary_source: Optional boundary KML/KMZ source path.
        best_fit: Optional report-only best-fit evidence.
        ignored_block_counts: Optional outlier block counts excluded from routing.
        boundary_fit: Optional GPS-footprint containment evidence.
        assignment_method: Stable policy label for this positive assignment.
        assignment_confidence: Optional confidence override for a positive
            boundary-containment match.

    Returns:
        JSON-compatible assignment payload for sorting and review consumers.
    """
    if is_route_boundary(block_id):
        raise ValueError(f"UgCS route boundary is not a vineyard block: {block_id}")
    field_counts, route_counts = _split_boundary_counts(block_counts)
    ignored_field_counts, ignored_route_counts = _split_boundary_counts(
        ignored_block_counts or {}
    )
    return _block_assignment_payload(
        _BlockAssignment(
            block_id=block_id,
            route_boundary_id=None,
            suggested_block_id=block_id,
            assignment_confidence=(
                assignment_confidence or ("high" if unmatched_point_count == 0 else "medium")
            ),
            assignment_method=assignment_method,
            point_count=point_count,
            block_counts=field_counts,
            route_boundary_counts=route_counts,
            unmatched_point_count=unmatched_point_count,
            ignored_block_counts=ignored_field_counts,
            ignored_route_boundary_counts=ignored_route_counts,
            ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
            boundary_source=boundary_source,
        )
    )


def build_route_boundary_assignment(
    *,
    route_boundary_id: str,
    point_count: int,
    block_counts: Mapping[str, int],
    unmatched_point_count: int,
    boundary_source: str | None,
    best_fit: Mapping[str, object] | None,
    ignored_block_counts: Mapping[str, int] | None,
    boundary_fit: Mapping[str, object] | None = None,
    assignment_method: str,
) -> dict[str, object]:
    """Build review-only evidence for a UgCS envelope spanning multiple blocks."""

    if not is_route_boundary(route_boundary_id):
        raise ValueError(
            f"Route-boundary evidence requires a route label: {route_boundary_id}"
        )
    field_counts, route_counts = _split_boundary_counts(block_counts)
    ignored_field_counts, ignored_route_counts = _split_boundary_counts(
        ignored_block_counts or {}
    )
    return _block_assignment_payload(
        _BlockAssignment(
            block_id=None,
            route_boundary_id=route_boundary_id,
            assignment_confidence="needs_review",
            assignment_method=assignment_method,
            point_count=point_count,
            block_counts=field_counts,
            route_boundary_counts=route_counts,
            unmatched_point_count=unmatched_point_count,
            ignored_block_counts=ignored_field_counts,
            ignored_route_boundary_counts=ignored_route_counts,
            ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
            suggested_block_id=None,
            suggested_route_boundary_id=route_boundary_id,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
            boundary_source=boundary_source,
            reasons=(
                f"UgCS route boundary {route_boundary_id} spans multiple vineyard blocks",
            ),
        )
    )


def _split_boundary_counts(
    counts: Mapping[str, int],
) -> tuple[dict[str, int], dict[str, int]]:
    """Partition field-block and UgCS route-boundary counts for report serialization."""

    fields = {
        str(boundary_id): int(count)
        for boundary_id, count in counts.items()
        if not is_route_boundary(str(boundary_id))
    }
    routes = {
        str(boundary_id): int(count)
        for boundary_id, count in counts.items()
        if is_route_boundary(str(boundary_id))
    }
    return ordered_block_count_payload(fields), ordered_block_count_payload(routes)


__all__ = [
    "build_block_assignment",
    "build_review_assignment",
    "build_route_boundary_assignment",
]
