"""Assign map-ingestion GPS evidence to vineyard boundary polygons.

The ingestion pipeline loads block boundaries from KML or KMZ files, then uses
the sorter-owned geometry helpers to keep point-in-polygon and nearest-block
behavior consistent between standalone sorting and map report enrichment.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from map.ingestion.spatial_best_fit import ROUTE_BOUNDARY_KIND, build_best_fit_analysis
from map.ingestion.spatial_kml import BlockPolygons, Coordinate
from map.ingestion.spatial_points import valid_lon_lat_points
from scripts.ihv_sorter.kml_blocks import (
    build_block_bounds,
    count_point_block_hits,
    nearest_block_across_points,
    ordered_block_count_payload,
    ranked_block_counts,
)

AUTO_SORT_ASSIGNMENT_CONFIDENCES = frozenset({"high", "medium"})
TAKEOFF_LANDING_OUTLIER_BLOCKS = frozenset({"H2", "H4", "I"})
TAKEOFF_LANDING_OUTLIER_RATIO = 0.01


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
        ignored_block_counts: Per-block hit counts excluded from the assignment
            calculation as takeoff/landing outliers.
        ignored_block_outlier_threshold_ratio: Strict ratio threshold used when
            excluding takeoff/landing outlier block hits.
        unmatched_point_count: Number of valid points outside every loaded
            boundary polygon.
        suggested_block_id: Review suggestion when a block is plausible but not
            safe to auto-route.
        nearest_block: Nearest boundary name when no points intersect a block.
        nearest_block_distance_m: Distance in meters for ``nearest_block``.
        best_fit: Report-only best-fit evidence for overlapping field and route
            boundary matches.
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
        return payload


def candidate_block_id_for_assignment(
    spatial_assignment: Mapping[str, object] | None,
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
    if spatial_assignment.get("assignment_confidence") not in AUTO_SORT_ASSIGNMENT_CONFIDENCES:
        return None
    block_id = spatial_assignment.get("block_id")
    block = str(block_id) if block_id else ""
    if block and _weak_route_boundary_best_fit(spatial_assignment.get("best_fit"), block):
        return None
    return block or None


def _review_assignment(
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
        boundary_source=boundary_source,
        reasons=(reason,),
    ).to_dict()


def _split_takeoff_landing_outlier_counts(
    block_counts: Mapping[str, int],
    point_count: int,
) -> tuple[dict[str, int], dict[str, int]]:
    """Return assignment counts with tiny takeoff/landing blocks separated.

    M3M and Mini flights often include a few takeoff or landing images near
    ``I``, ``H2``, or ``H4``. Those points should not convert an otherwise
    clean set into a mixed-block review item when they collectively represent
    less than 1% of the valid GPS evidence. The helper keeps the only available
    block evidence intact so small single-block sets still assign normally.
    """

    ordered_counts = ordered_block_count_payload(block_counts)
    if point_count <= 0 or len(ordered_counts) <= 1:
        return ordered_counts, {}

    eligible_outliers = {
        block_id: count
        for block_id, count in ordered_counts.items()
        if block_id.strip().upper() in TAKEOFF_LANDING_OUTLIER_BLOCKS
    }
    if (
        not eligible_outliers
        or sum(eligible_outliers.values()) / point_count >= TAKEOFF_LANDING_OUTLIER_RATIO
    ):
        return ordered_counts, {}

    retained = {
        block_id: count
        for block_id, count in ordered_counts.items()
        if block_id not in eligible_outliers
    }
    if not retained:
        return ordered_counts, {}
    return retained, eligible_outliers


def assign_points_to_block(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
    *,
    boundary_source: str | None = None,
) -> dict[str, object]:
    """Assign GPS points to a vineyard block and confidence level.

    Invalid longitude/latitude pairs are filtered out before matching. A single
    winning block is returned as high confidence when all valid points intersect
    it, medium confidence when some valid points miss, and ``needs_review`` when
    boundaries are missing, points tie, points hit multiple blocks, or all
    points fall outside the loaded boundaries.

    Args:
        points: Longitude/latitude pairs from embedded metadata, sidecars, or
            capture geometry.
        block_polygons: Boundary polygons keyed by block label.
        boundary_source: Optional KML/KMZ source path included in the result.

    Returns:
        JSON-compatible assignment payload consumed by sorting candidates,
        review queues, and spatial classification reports.
    """

    valid_points = valid_lon_lat_points(points)
    if not valid_points:
        return _review_assignment(
            assignment_method="no_gps_points",
            point_count=0,
            unmatched_point_count=0,
            boundary_source=boundary_source,
            reason="no GPS points available for block assignment",
        )
    if not block_polygons:
        return _review_assignment(
            assignment_method="missing_block_boundaries",
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
            reason="block boundaries were not loaded",
        )

    block_bounds = build_block_bounds(block_polygons)
    point_hits = count_point_block_hits(
        valid_points,
        block_polygons,
        block_bounds,
        unmatched_label=None,
    )
    block_counts = point_hits.block_counts
    unmatched_count = point_hits.unmatched_point_count

    if not block_counts:
        nearest = nearest_block_across_points(valid_points, block_polygons)
        return _review_assignment(
            assignment_method="nearest_block_review",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points do not intersect any block polygons",
            nearest_block=nearest,
        )

    assignment_counts, ignored_block_counts = _split_takeoff_landing_outlier_counts(
        block_counts,
        len(valid_points),
    )
    best_fit = build_best_fit_analysis(assignment_counts, len(valid_points))
    ranked = ranked_block_counts(assignment_counts)
    top_block, top_count = ranked[0]
    suggested_block = _best_fit_suggestion(best_fit, top_block)
    if _weak_route_boundary_best_fit(best_fit, top_block):
        return _review_assignment(
            assignment_method="weak_route_boundary_fit",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="route-boundary GPS fit is too weak for automated sorting",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
        )
    if len(ranked) > 1 and ranked[1][1] == top_count:
        return _review_assignment(
            assignment_method="tied_gps_block_counts",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points tie across multiple block assignments",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
        )
    if len(ranked) > 1:
        return _review_assignment(
            assignment_method="multi_block_gps_intersection",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points intersect multiple blocks",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
        )

    return BlockAssignment(
        block_id=top_block,
        suggested_block_id=top_block,
        assignment_confidence="high" if unmatched_count == 0 else "medium",
        assignment_method="gps_polygon_intersection",
        point_count=len(valid_points),
        block_counts={top_block: top_count},
        unmatched_point_count=unmatched_count,
        ignored_block_counts=ignored_block_counts,
        ignored_block_outlier_threshold_ratio=TAKEOFF_LANDING_OUTLIER_RATIO,
        best_fit=best_fit,
        boundary_source=boundary_source,
    ).to_dict()


def _best_fit_suggestion(
    best_fit: Mapping[str, object] | None,
    fallback_block_id: str,
) -> str:
    if isinstance(best_fit, Mapping) and best_fit.get("confidence") in {"high", "medium"}:
        block_id = str(best_fit.get("block_id") or "").strip()
        if block_id:
            return block_id
    return fallback_block_id


def _weak_route_boundary_best_fit(
    best_fit: object,
    block_id: str,
) -> bool:
    if not isinstance(best_fit, Mapping):
        return False
    if best_fit.get("boundary_kind") != ROUTE_BOUNDARY_KIND:
        return False
    if str(best_fit.get("block_id") or "") != block_id:
        return False
    return best_fit.get("confidence") == "low"
