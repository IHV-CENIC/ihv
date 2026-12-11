"""Assign map-ingestion GPS evidence to vineyard boundary polygons.

The ingestion pipeline collects point and footprint evidence from typed boundaries.
A private decision record binds that evidence across containment, point voting, and
review fallthrough. Geometry and stable payload serialization retain their direct owners.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence
from ingestion.spatial.spatial_assignment_outliers import (
    split_takeoff_landing_outlier_counts as _split_takeoff_landing_outlier_counts,
)
from ingestion.spatial.spatial_assignment_payload import (
    SpatialAssignmentEvidence as _SpatialAssignmentEvidence,
)
from ingestion.spatial.spatial_boundary_fit import (
    build_boundary_fit_analysis as _build_boundary_fit_analysis,
)
from ingestion.spatial.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from ingestion.spatial.spatial_kml import Coordinate as _Coordinate
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons as _SpatialBoundaryPolygons
from dataclasses import dataclass as _dataclass
from functools import partial as _partial
from typing import Any as _Any, Iterable as _Iterable, cast as _cast
from ingestion.spatial.spatial_boundary_fit import (
    boundary_fit_best_match as _boundary_fit_best_match,
)
from ingestion.spatial.spatial_best_fit import (
    best_fit_block_suggestion as _best_fit_block_suggestion,
    build_best_fit_analysis as _build_best_fit_analysis,
)
from ingestion.spatial.block_hit_summaries import ranked_block_counts as _ranked_block_counts
from ingestion.spatial.spatial_points import valid_lon_lat_points as _valid_lon_lat_points
from ingestion.spatial.block_hit_summaries import (
    count_point_block_hits as _count_point_block_hits,
)
from ingestion.spatial.block_polygon_lookup import (
    build_block_bounds as _build_block_bounds,
    blocks_for_point as _blocks_for_point,
)
from ingestion.spatial.kml_distance import (
    nearest_block_across_points as _nearest_block_across_points,
)

_AUTO_SORT_ASSIGNMENT_CONFIDENCES = frozenset({"high", "medium"})


@_dataclass(frozen=True)
class _AssignmentPolicy:
    """Bind one capture's shared evidence to complete spatial assignment policy.

    Attributes:
        evidence: Counts, source, outliers, and footprint evidence shared by all decisions.
    """

    evidence: _SpatialAssignmentEvidence

    def footprint(self) -> dict[str, object] | None:
        """Build containment-first output from one capture's shared evidence.

        Returns:
            A positive or review payload when footprint policy can decide. Return None when
            neither footprint nor point hits exist, so the caller can use nearest-block review.
        """
        if not self.evidence.boundary_fit:
            return self.insufficient_footprint()
        contained_fields = _boundary_ids(self.evidence.boundary_fit, "contained_field_blocks")
        contained_routes = _boundary_ids(
            self.evidence.boundary_fit, "contained_route_boundaries"
        )
        if len(contained_fields) == 1:
            block_id = contained_fields[0]
            best_fit = _boundary_fit_best_match(
                self.evidence.boundary_fit, preferred_block_id=block_id
            )
            weak_identity_reason = self.weak_field_identity_reason(block_id, best_fit=best_fit)
            if weak_identity_reason:
                majority_block, majority_route = self.strict_point_majority()
                return self.evidence.review(
                    assignment_method="contained_field_low_identity",
                    reason=(
                        f"GPS footprint contains field {block_id}, "
                        "but fewer than half of capture "
                        f"points support that field {weak_identity_reason}"
                    ),
                    suggested_block_id=majority_block,
                    suggested_route_boundary_id=majority_route,
                    best_fit=best_fit,
                )
            return self.evidence.block(
                block_id=block_id,
                best_fit=best_fit,
                assignment_method="gps_footprint_contains_field_block",
                assignment_confidence="high"
                if (best_fit or {}).get("identity_confidence") == "high"
                else "medium",
            )
        if contained_fields:
            return self.multi_field(contained_fields, contained_routes)
        if contained_routes:
            best_fit = _boundary_fit_best_match(self.evidence.boundary_fit, prefer_route=True)
            route_boundary_id = str(
                (best_fit or {}).get("route_boundary_id") or contained_routes[0]
            )
            return self.evidence.route(
                route_boundary_id=route_boundary_id,
                best_fit=best_fit,
                assignment_method="gps_footprint_contains_route_boundary",
            )
        return self.partial_coverage()

    def insufficient_footprint(self) -> dict[str, object] | None:
        """Build review evidence for point hits that cannot form a footprint."""
        ranked_blocks = _ranked_block_counts(self.evidence.block_counts)
        ranked_routes = _ranked_block_counts(self.evidence.route_boundary_counts)
        if not ranked_blocks and (not ranked_routes):
            return None
        return self.evidence.review(
            assignment_method="insufficient_gps_footprint",
            reason=(
                "at least three non-collinear GPS points are required for "
                "capture-footprint boundary matching"
            ),
            suggested_block_id=ranked_blocks[0][0] if ranked_blocks else None,
            suggested_route_boundary_id=ranked_routes[0][0] if not ranked_blocks else None,
        )

    def multi_field(
        self,
        contained_fields: list[str],
        contained_routes: list[str],
    ) -> dict[str, object]:
        """Build review evidence for a footprint containing multiple field blocks.

        Args:
            contained_fields: Physical blocks fully contained by the footprint.
            contained_routes: Separately typed route envelopes fully contained by it.

        Returns:
            Review output with the selected field or route suggestion and shared evidence.
        """
        # This branch follows the nonempty footprint gate in footprint.
        boundary_fit = _cast(_Mapping[str, object], self.evidence.boundary_fit)
        connected = bool(boundary_fit.get("contained_field_blocks_connected"))
        prefer_route = connected and bool(contained_routes)
        best_fit = _boundary_fit_best_match(
            self.evidence.boundary_fit, prefer_route=prefer_route
        )
        suggested_route = str((best_fit or {}).get("route_boundary_id") or "") or None
        suggested_block = (
            None
            if suggested_route
            else str((best_fit or {}).get("block_id") or "") or contained_fields[0]
        )
        reason = (
            "GPS footprint contains physically nonadjacent field blocks"
            if not connected
            else "GPS footprint contains or overlaps multiple field blocks"
        )
        return self.evidence.review(
            assignment_method="multi_block_boundary_containment",
            reason=reason,
            suggested_block_id=suggested_block,
            suggested_route_boundary_id=suggested_route,
            best_fit=best_fit,
        )

    def partial_coverage(self) -> dict[str, object]:
        """Build review evidence when a footprint contains no complete boundary."""
        majority_block, majority_route = self.strict_point_majority()
        ranked_blocks = _ranked_block_counts(self.evidence.block_counts)
        preferred_block = majority_block or (
            ranked_blocks[0][0] if ranked_blocks and majority_route is None else None
        )
        best_fit = _boundary_fit_best_match(
            self.evidence.boundary_fit,
            prefer_route=majority_route is not None,
            preferred_block_id=preferred_block,
        )
        majority_boundary = majority_block or majority_route
        reason = (
            "GPS footprint does not fully contain a field or UgCS route boundary; "
            f"strict GPS point majority supports incomplete {majority_boundary} coverage"
            if majority_boundary
            else (
                "GPS footprint does not fully contain a field or UgCS route boundary "
                "and no boundary has a strict GPS point majority"
            )
        )
        return self.evidence.review(
            assignment_method="partial_boundary_coverage",
            reason=reason,
            suggested_block_id=majority_block,
            suggested_route_boundary_id=majority_route,
            best_fit=best_fit,
        )

    def weak_field_identity_reason(
        self,
        block_id: str,
        *,
        best_fit: _Mapping[str, object] | None,
    ) -> str | None:
        """Explain when low-identity containment is unsafe to auto-route.

        Args:
            block_id: Sole contained physical field under consideration.
            best_fit: Preferred-field fit chosen from the bound footprint analysis.

        Returns:
            The weak-identity reason, or None when the containment can route normally.
        """
        if self.evidence.point_count <= 0 or not isinstance(best_fit, _Mapping):
            return None
        identity_ratio = float(_cast(_Any, best_fit.get("identity_ratio") or 0.0))
        if str(best_fit.get("block_id") or "") != block_id or identity_ratio >= 0.5:
            return None
        ranked_routes = _ranked_block_counts(self.evidence.route_boundary_counts)
        if ranked_routes and ranked_routes[0][1] / self.evidence.point_count >= 0.75:
            return "while a route boundary dominates"
        # This helper is called only after the nonempty footprint gate.
        boundary_fit = _cast(_Mapping[str, object], self.evidence.boundary_fit)
        if int(_cast(_Any, boundary_fit.get("footprint_segment_count") or 1)) > 1:
            return "and the capture has multiple disconnected GPS segments"
        return None

    def strict_point_majority(self) -> tuple[str | None, str | None]:
        """Return a strict field majority, else a separately typed route majority."""
        for counts, route_category in (
            (self.evidence.block_counts, False),
            (self.evidence.route_boundary_counts, True),
        ):
            ranked = _ranked_block_counts(counts)
            if ranked and ranked[0][1] * 2 > self.evidence.point_count:
                if route_category:
                    return (None, ranked[0][0])
                return (ranked[0][0], None)
        return (None, None)

    def point(self, *, capture_context: _SpatialCaptureContext) -> dict[str, object]:
        """Build point-vote output from one capture's shared evidence.

        Args:
            capture_context: Capture policy used for strict single-block sources.

        Returns:
            A positive output for a clear block or strict majority, otherwise review output.
        """
        best_fit = _build_best_fit_analysis(
            self.evidence.block_counts,
            self.evidence.route_boundary_counts,
            self.evidence.point_count,
        )
        review_assignment = _partial(self.evidence.review, best_fit=best_fit)
        ranked = _ranked_block_counts(self.evidence.block_counts)
        if not ranked:
            route_ranked = _ranked_block_counts(self.evidence.route_boundary_counts)
            top_route = route_ranked[0][0]
            return review_assignment(
                assignment_method="route_boundary_gps_intersection",
                reason="UgCS route boundary spans multiple vineyard blocks",
                suggested_route_boundary_id=top_route,
            )
        top_block, top_count = ranked[0]
        suggested_block = _best_fit_block_suggestion(best_fit, top_block)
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
            and (top_count * 2 > self.evidence.point_count)
        ):
            return self.evidence.block(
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
        return self.evidence.block(
            block_id=top_block, block_counts={top_block: top_count}, best_fit=best_fit
        )


def _boundary_ids(boundary_fit: _Mapping[str, object], key: str) -> list[str]:
    """Return nonblank boundary identifiers from one fit-analysis field."""
    return [
        str(value)
        for value in _cast(_Iterable[object], boundary_fit.get(key) or [])
        if str(value).strip()
    ]


def _single_block_majority_method(context: _SpatialCaptureContext) -> str:
    """Return the source-specific strict-majority assignment method label."""
    if str(context.asset_class or "") == "i360_row_video":
        return "i360_majority_gps_polygon_intersection"
    return "single_block_source_majority_gps_polygon_intersection"


def candidate_block_id_for_assignment(
    spatial_assignment: _Mapping[str, object] | None,
) -> str | None:
    """Return the block ID that is safe for an automated sorting candidate.

    Args:
        spatial_assignment: Assignment payload returned by
            ``assign_points_to_block``.

    Returns:
        The assignment ``block_id`` when confidence allows automated routing, or
        ``None`` when the set still needs review.
    """
    if not spatial_assignment:
        return None
    if (
        spatial_assignment.get("assignment_confidence")
        not in _AUTO_SORT_ASSIGNMENT_CONFIDENCES
    ):
        return None
    block_id = spatial_assignment.get("block_id")
    block = str(block_id) if block_id else ""
    return block or None


def assign_points_to_block(
    points: _Sequence[_Coordinate],
    boundaries: _SpatialBoundaryPolygons,
    *,
    boundary_source: str | None = None,
    capture_context: _SpatialCaptureContext | None = None,
) -> dict[str, object]:
    """Assign GPS points to a vineyard block and confidence level.

    Invalid longitude/latitude pairs are filtered out before matching. Drone
    captures use footprint containment policy, while ordinary and single-block
    captures use ranked point hits. Ambiguous evidence, missing boundaries, and
    outside-polygon samples remain in operator review.

    Args:
        points: Longitude/latitude pairs from embedded metadata, sidecars, or
            capture geometry.
        boundaries: Separately typed physical-block and UgCS-route polygons.
        boundary_source: Optional typed boundary source identifier included in the result.
        capture_context: Optional capture type metadata used to scope
            source-specific route boundaries.

    Returns:
        JSON-compatible assignment payload consumed by sorting candidates,
        review queues, and spatial classification reports.
    """
    valid_points = _valid_lon_lat_points(points)
    if not valid_points:
        return _SpatialAssignmentEvidence(
            point_count=0, unmatched_point_count=0, boundary_source=boundary_source
        ).review(
            assignment_method="no_gps_points",
            reason="no GPS points available for block assignment",
        )
    if not boundaries.vineyard_blocks and (not boundaries.ugcs_route_boundaries):
        return _SpatialAssignmentEvidence(
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
        ).review(
            assignment_method="missing_block_boundaries",
            reason="block boundaries were not loaded",
        )
    context = capture_context or _SpatialCaptureContext()
    use_footprint_assignment = capture_context is not None and (
        not context.requires_single_block()
    )
    assignment_boundaries = context.applicable_boundaries(boundaries)
    if not assignment_boundaries.vineyard_blocks and (
        not assignment_boundaries.ugcs_route_boundaries
    ):
        return _SpatialAssignmentEvidence(
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
        ).review(
            assignment_method="missing_applicable_block_boundaries",
            reason="no applicable block boundaries were loaded for this capture type",
        )
    block_bounds = _build_block_bounds(assignment_boundaries.vineyard_blocks)
    block_hits = _count_point_block_hits(
        valid_points, assignment_boundaries.vineyard_blocks, block_bounds, unmatched_label=None
    )
    route_bounds = _build_block_bounds(assignment_boundaries.ugcs_route_boundaries)
    route_hits = _count_point_block_hits(
        valid_points,
        assignment_boundaries.ugcs_route_boundaries,
        route_bounds,
        unmatched_label=None,
    )
    block_counts = block_hits.block_counts
    route_boundary_counts = route_hits.block_counts
    unmatched_count = sum(
        (
            not _blocks_for_point(
                point[0],
                point[1],
                assignment_boundaries.vineyard_blocks,
                block_bounds=block_bounds,
            )
            and (
                not _blocks_for_point(
                    point[0],
                    point[1],
                    assignment_boundaries.ugcs_route_boundaries,
                    block_bounds=route_bounds,
                )
            )
            for point in valid_points
        )
    )
    boundary_fit = _build_boundary_fit_analysis(valid_points, assignment_boundaries)
    assignment_counts, ignored_block_counts = (
        _split_takeoff_landing_outlier_counts(block_counts, len(valid_points))
        if block_counts
        else ({}, {})
    )
    evidence = _SpatialAssignmentEvidence(
        block_counts=assignment_counts,
        route_boundary_counts=route_boundary_counts,
        ignored_block_counts=ignored_block_counts,
        point_count=len(valid_points),
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
        boundary_fit=boundary_fit,
    )
    policy = _AssignmentPolicy(evidence)
    if use_footprint_assignment:
        footprint_assignment = policy.footprint()
        if footprint_assignment is not None:
            return footprint_assignment
    if not block_counts and (not route_boundary_counts):
        nearest = (
            _nearest_block_across_points(valid_points, assignment_boundaries.vineyard_blocks)
            if assignment_boundaries.vineyard_blocks
            else None
        )
        return evidence.review(
            assignment_method="nearest_block_review",
            reason="GPS points do not intersect any vineyard-block polygons",
            nearest_block=nearest,
        )
    return policy.point(capture_context=context)


__all__ = ["assign_points_to_block", "candidate_block_id_for_assignment"]
