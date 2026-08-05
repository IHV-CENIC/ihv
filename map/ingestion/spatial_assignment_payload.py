"""Serialize spatial-assignment decisions for map-ingestion reports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from map.ingestion.spatial_assignment_outliers import TAKEOFF_LANDING_OUTLIER_RATIO
from map.ingestion.spatial_route_boundaries import is_route_boundary
from scripts.ihv_sorter.kml_blocks import ordered_block_count_payload


@dataclass(frozen=True)
class BlockAssignment:
    """Result payload for one GPS-to-block assignment decision.

    The dataclass keeps the JSON report shape explicit while the assignment
    helper evaluates whether GPS evidence is strong enough to auto-route a media
    set or should remain in operator review.

    Attributes:
        block_id: Auto-assigned block when the evidence is high or medium
            confidence; otherwise ``None``.
        route_boundary_id: Review-only UgCS mission envelope evidence; never a block.
        assignment_confidence: Stable confidence label used by sorting and
            review queues.
        assignment_method: Stable method label explaining the branch that
            produced the result.
        point_count: Number of valid longitude/latitude points considered.
        block_counts: Per-block polygon hit counts for valid GPS points.
        route_boundary_counts: Per-route-envelope hit counts, kept separate from blocks.
        unmatched_point_count: Number of valid points outside every loaded
            boundary polygon.
        ignored_block_counts: Per-block hit counts excluded from the assignment
            calculation as takeoff/landing outliers.
        ignored_block_outlier_threshold_ratio: Strict ratio threshold used when
            excluding takeoff/landing outlier block hits.
        suggested_block_id: Review suggestion when a block is plausible but not
            safe to auto-route.
        suggested_route_boundary_id: Review-only UgCS envelope suggestion.
        nearest_block: Nearest boundary name when no points intersect a block.
        nearest_block_distance_m: Distance in meters for ``nearest_block``.
        best_fit: Report-only best-fit evidence for overlapping field and route
            boundary matches.
        boundary_fit: GPS-footprint containment evidence for field and route
            boundaries.
        boundary_source: Optional KML/KMZ source path echoed into reports.
        reasons: Operator-facing review reasons.
    """

    block_id: str | None
    route_boundary_id: str | None
    assignment_confidence: str
    assignment_method: str
    point_count: int
    block_counts: dict[str, int]
    route_boundary_counts: dict[str, int]
    unmatched_point_count: int
    ignored_block_counts: dict[str, int] | None = None
    ignored_route_boundary_counts: dict[str, int] | None = None
    ignored_block_outlier_threshold_ratio: float | None = None
    suggested_block_id: str | None = None
    suggested_route_boundary_id: str | None = None
    nearest_block: str | None = None
    nearest_block_distance_m: float | None = None
    best_fit: Mapping[str, object] | None = None
    boundary_fit: Mapping[str, object] | None = None
    boundary_source: str | None = None
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize the assignment in the stable report schema.

        Returns:
            JSON-compatible assignment fields with optional boundary and
            nearest-block details included only when they were computed.
        """
        payload: dict[str, object] = {
            "assignment_confidence": self.assignment_confidence,
            "assignment_method": self.assignment_method,
            "block_counts": self.block_counts,
            "block_id": self.block_id,
            "point_count": self.point_count,
            "reasons": list(self.reasons),
            "suggested_block_id": self.suggested_block_id,
            "unmatched_point_count": self.unmatched_point_count,
        }
        if self.route_boundary_id is not None:
            payload["route_boundary_id"] = self.route_boundary_id
        if self.route_boundary_counts:
            payload["route_boundary_counts"] = self.route_boundary_counts
        if self.suggested_route_boundary_id is not None:
            payload["suggested_route_boundary_id"] = self.suggested_route_boundary_id
        if self.boundary_source is not None:
            payload["boundary_source"] = self.boundary_source
        if self.ignored_block_counts:
            payload["ignored_block_counts"] = self.ignored_block_counts
        if self.ignored_route_boundary_counts:
            payload["ignored_route_boundary_counts"] = self.ignored_route_boundary_counts
        if (
            self.ignored_block_counts or self.ignored_route_boundary_counts
        ) and self.ignored_block_outlier_threshold_ratio is not None:
            payload["ignored_block_outlier_threshold_ratio"] = (
                self.ignored_block_outlier_threshold_ratio
            )
        if self.nearest_block is not None:
            payload["nearest_block"] = self.nearest_block
        if self.nearest_block_distance_m is not None:
            payload["nearest_block_distance_m"] = round(self.nearest_block_distance_m, 3)
        if self.best_fit:
            payload["best_fit"] = dict(self.best_fit)
        if self.boundary_fit:
            payload["boundary_fit"] = dict(self.boundary_fit)
        return payload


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
    return BlockAssignment(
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
    ).to_dict()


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
    return BlockAssignment(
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
    ).to_dict()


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
    return BlockAssignment(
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
        reasons=(f"UgCS route boundary {route_boundary_id} spans multiple vineyard blocks",),
    ).to_dict()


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
    "BlockAssignment",
    "build_block_assignment",
    "build_review_assignment",
    "build_route_boundary_assignment",
]
