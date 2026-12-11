"""Bind shared spatial evidence to point and footprint decision payloads.

Policies select identities, reasons, and confidence. This owner keeps source,
counts, outliers, and footprint evidence together through stable serialization.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ingestion.spatial.spatial_assignment_contract import (
    BlockAssignment as _BlockAssignment,
    block_assignment_payload as _block_assignment_payload,
)
from ingestion.spatial.spatial_assignment_outliers import TAKEOFF_LANDING_OUTLIER_RATIO
from ingestion.spatial.block_hit_summaries import ordered_block_count_payload


@dataclass(frozen=True, kw_only=True)
class SpatialAssignmentEvidence:
    """Bind one capture's shared evidence without copying or changing its mappings.

    Attributes:
        point_count: Number of valid GPS points.
        unmatched_point_count: Points outside all applicable polygons.
        boundary_source: Optional boundary source recorded in reports.
        block_counts: Physical-block hits retained after outlier filtering.
        route_boundary_counts: Separately typed UgCS route-envelope hits.
        ignored_block_counts: Physical-block hits excluded as endpoint outliers.
        boundary_fit: Optional precomputed footprint containment evidence.
    """

    point_count: int
    unmatched_point_count: int
    boundary_source: str | None
    block_counts: Mapping[str, int] = field(default_factory=dict)
    route_boundary_counts: Mapping[str, int] = field(default_factory=dict)
    ignored_block_counts: Mapping[str, int] = field(default_factory=dict)
    boundary_fit: Mapping[str, object] | None = None

    def review(
        self,
        *,
        assignment_method: str,
        reason: str,
        suggested_block_id: str | None = None,
        suggested_route_boundary_id: str | None = None,
        nearest_block: tuple[str, float] | None = None,
        best_fit: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        """Build review output from this evidence and the selected policy reason.

        Args:
            assignment_method: Stable label for the decision branch.
            reason: Reason that prevents automatic routing.
            suggested_block_id: Optional physical-block hint.
            suggested_route_boundary_id: Optional route-envelope hint.
            nearest_block: Optional nearest physical block and distance in metres.
            best_fit: Optional branch-specific best-fit evidence.

        Returns:
            The stable review payload, including bound evidence and optional hints.
        """
        nearest_block_id = nearest_block[0] if nearest_block is not None else None
        nearest_block_distance = nearest_block[1] if nearest_block is not None else None
        review_suggestion = suggested_block_id or nearest_block_id
        return _block_assignment_payload(
            _BlockAssignment(
                block_id=None,
                route_boundary_id=None,
                assignment_confidence="needs_review",
                assignment_method=assignment_method,
                point_count=self.point_count,
                block_counts=ordered_block_count_payload(self.block_counts or {}),
                route_boundary_counts=ordered_block_count_payload(
                    self.route_boundary_counts or {}
                ),
                unmatched_point_count=self.unmatched_point_count,
                ignored_block_counts=ordered_block_count_payload(
                    self.ignored_block_counts or {}
                ),
                ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
                suggested_block_id=review_suggestion,
                suggested_route_boundary_id=suggested_route_boundary_id,
                nearest_block=nearest_block_id,
                nearest_block_distance_m=nearest_block_distance,
                best_fit=best_fit,
                boundary_fit=self.boundary_fit,
                boundary_source=self.boundary_source,
                reasons=(reason,),
            )
        )

    def block(
        self,
        *,
        block_id: str,
        best_fit: Mapping[str, object] | None,
        assignment_method: str = "gps_polygon_intersection",
        assignment_confidence: str | None = None,
        block_counts: Mapping[str, int] | None = None,
    ) -> dict[str, object]:
        """Build a positive block output from this evidence and the winning identity.

        Args:
            block_id: Winning physical vineyard block.
            best_fit: Optional branch-specific best-fit evidence.
            assignment_method: Stable label for the positive decision.
            assignment_confidence: Optional override of unmatched-point confidence.
            block_counts: Optional winning-only counts used by point policy.

        Returns:
            The stable positive payload with this evidence and the winning block.
        """
        return _block_assignment_payload(
            _BlockAssignment(
                block_id=block_id,
                route_boundary_id=None,
                suggested_block_id=block_id,
                assignment_confidence=assignment_confidence
                or ("high" if self.unmatched_point_count == 0 else "medium"),
                assignment_method=assignment_method,
                point_count=self.point_count,
                block_counts=ordered_block_count_payload(
                    self.block_counts if block_counts is None else block_counts
                ),
                route_boundary_counts=ordered_block_count_payload(self.route_boundary_counts),
                unmatched_point_count=self.unmatched_point_count,
                ignored_block_counts=ordered_block_count_payload(
                    self.ignored_block_counts or {}
                ),
                ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
                best_fit=best_fit,
                boundary_fit=self.boundary_fit,
                boundary_source=self.boundary_source,
            )
        )

    def route(
        self,
        *,
        route_boundary_id: str,
        best_fit: Mapping[str, object] | None,
        assignment_method: str,
    ) -> dict[str, object]:
        """Build review output for a route envelope that spans physical blocks.

        Args:
            route_boundary_id: Selected UgCS route envelope.
            best_fit: Optional branch-specific best-fit evidence.
            assignment_method: Stable label for the route decision.

        Returns:
            The stable route-review payload with bound evidence.
        """
        return _block_assignment_payload(
            _BlockAssignment(
                block_id=None,
                route_boundary_id=route_boundary_id,
                assignment_confidence="needs_review",
                assignment_method=assignment_method,
                point_count=self.point_count,
                block_counts=ordered_block_count_payload(self.block_counts),
                route_boundary_counts=ordered_block_count_payload(self.route_boundary_counts),
                unmatched_point_count=self.unmatched_point_count,
                ignored_block_counts=ordered_block_count_payload(
                    self.ignored_block_counts or {}
                ),
                ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
                suggested_block_id=None,
                suggested_route_boundary_id=route_boundary_id,
                best_fit=best_fit,
                boundary_fit=self.boundary_fit,
                boundary_source=self.boundary_source,
                reasons=(
                    f"UgCS route boundary {route_boundary_id} spans multiple vineyard blocks",
                ),
            )
        )


__all__ = ["SpatialAssignmentEvidence"]
