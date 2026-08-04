"""Serialize spatial-assignment decisions for map-ingestion reports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from map.ingestion.spatial_assignment_outliers import TAKEOFF_LANDING_OUTLIER_RATIO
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
        assignment_confidence: Stable confidence label used by sorting and
            review queues.
        assignment_method: Stable method label explaining the branch that
            produced the result.
        point_count: Number of valid longitude/latitude points considered.
        block_counts: Per-block polygon hit counts for valid GPS points.
        unmatched_point_count: Number of valid points outside every loaded
            boundary polygon.
        ignored_block_counts: Per-block hit counts excluded from the assignment
            calculation as takeoff/landing outliers.
        ignored_block_outlier_threshold_ratio: Strict ratio threshold used when
            excluding takeoff/landing outlier block hits.
        suggested_block_id: Review suggestion when a block is plausible but not
            safe to auto-route.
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
    assignment_confidence: str
    assignment_method: str
    point_count: int
    block_counts: dict[str, int]
    unmatched_point_count: int
    ignored_block_counts: dict[str, int] | None = None
    ignored_block_outlier_threshold_ratio: float | None = None
    suggested_block_id: str | None = None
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
        if self.boundary_source is not None:
            payload["boundary_source"] = self.boundary_source
        if self.ignored_block_counts:
            payload["ignored_block_counts"] = self.ignored_block_counts
        if (
            self.ignored_block_counts
            and self.ignored_block_outlier_threshold_ratio is not None
        ):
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
    return BlockAssignment(
        block_id=None,
        assignment_confidence="needs_review",
        assignment_method=assignment_method,
        point_count=point_count,
        block_counts=ordered_block_count_payload(block_counts or {}),
        unmatched_point_count=unmatched_point_count,
        ignored_block_counts=ordered_block_count_payload(ignored_block_counts or {}),
        ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
        suggested_block_id=review_suggestion,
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
    return BlockAssignment(
        block_id=block_id,
        suggested_block_id=block_id,
        assignment_confidence=(
            assignment_confidence or ("high" if unmatched_point_count == 0 else "medium")
        ),
        assignment_method=assignment_method,
        point_count=point_count,
        block_counts=dict(block_counts),
        unmatched_point_count=unmatched_point_count,
        ignored_block_counts=dict(ignored_block_counts or {}),
        ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
        boundary_source=boundary_source,
    ).to_dict()


__all__ = ["BlockAssignment", "build_block_assignment", "build_review_assignment"]
