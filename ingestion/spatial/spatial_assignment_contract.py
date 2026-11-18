"""Own the spatial-assignment data contract and stable report serialization."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class BlockAssignment:
    """Represent one GPS-to-block assignment decision.

    Attributes:
        block_id: Auto-assigned vineyard block, or ``None`` for review-only evidence.
        route_boundary_id: Review-only UgCS mission envelope; never a vineyard block.
        assignment_confidence: Stable confidence label used by sorting and review queues.
        assignment_method: Stable method label explaining the decision branch.
        point_count: Number of valid longitude/latitude points considered.
        block_counts: Per-block polygon hit counts for valid GPS points.
        route_boundary_counts: Per-route-envelope hit counts, separate from vineyard blocks.
        unmatched_point_count: Valid points outside every loaded boundary polygon.
        ignored_block_counts: Field-block hits excluded as takeoff/landing outliers.
        ignored_route_boundary_counts: Route-envelope hits excluded as outliers.
        ignored_block_outlier_threshold_ratio: Strict ratio used for outlier exclusion.
        suggested_block_id: Review suggestion when a vineyard block is plausible.
        suggested_route_boundary_id: Review-only UgCS envelope suggestion.
        nearest_block: Nearest vineyard boundary when no point intersects a block.
        nearest_block_distance_m: Distance in metres for ``nearest_block``.
        best_fit: Report-only best-fit evidence for overlapping boundaries.
        boundary_fit: GPS-footprint containment evidence.
        boundary_source: Optional typed boundary source identifier echoed into reports.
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


def block_assignment_payload(assignment: BlockAssignment) -> dict[str, object]:
    """Serialize one assignment into the stable JSON report schema.

    Args:
        assignment: Immutable assignment decision and optional evidence.

    Returns:
        JSON-compatible fields with optional evidence only when it was computed.
    """

    payload: dict[str, object] = {
        "assignment_confidence": assignment.assignment_confidence,
        "assignment_method": assignment.assignment_method,
        "block_counts": assignment.block_counts,
        "block_id": assignment.block_id,
        "point_count": assignment.point_count,
        "reasons": list(assignment.reasons),
        "suggested_block_id": assignment.suggested_block_id,
        "unmatched_point_count": assignment.unmatched_point_count,
    }
    payload.update(_identity_payload(assignment))
    payload.update(_ignored_counts_payload(assignment))
    payload.update(_fit_payload(assignment))
    return payload


def _identity_payload(assignment: BlockAssignment) -> dict[str, object]:
    """Serialize optional route, source, and nearest-block identity fields."""

    payload: dict[str, object] = {}
    if assignment.route_boundary_id is not None:
        payload["route_boundary_id"] = assignment.route_boundary_id
    if assignment.route_boundary_counts:
        payload["route_boundary_counts"] = assignment.route_boundary_counts
    if assignment.suggested_route_boundary_id is not None:
        payload["suggested_route_boundary_id"] = assignment.suggested_route_boundary_id
    if assignment.boundary_source is not None:
        payload["boundary_source"] = assignment.boundary_source
    if assignment.nearest_block is not None:
        payload["nearest_block"] = assignment.nearest_block
    if assignment.nearest_block_distance_m is not None:
        payload["nearest_block_distance_m"] = round(
            assignment.nearest_block_distance_m,
            3,
        )
    return payload


def _ignored_counts_payload(assignment: BlockAssignment) -> dict[str, object]:
    """Serialize optional takeoff/landing outlier evidence."""

    payload: dict[str, object] = {}
    if assignment.ignored_block_counts:
        payload["ignored_block_counts"] = assignment.ignored_block_counts
    if assignment.ignored_route_boundary_counts:
        payload["ignored_route_boundary_counts"] = assignment.ignored_route_boundary_counts
    has_ignored_counts = bool(
        assignment.ignored_block_counts or assignment.ignored_route_boundary_counts
    )
    if has_ignored_counts and assignment.ignored_block_outlier_threshold_ratio is not None:
        payload["ignored_block_outlier_threshold_ratio"] = (
            assignment.ignored_block_outlier_threshold_ratio
        )
    return payload


def _fit_payload(assignment: BlockAssignment) -> dict[str, object]:
    """Serialize optional best-fit and footprint-containment evidence."""

    payload: dict[str, object] = {}
    if assignment.best_fit:
        payload["best_fit"] = dict(assignment.best_fit)
    if assignment.boundary_fit:
        payload["boundary_fit"] = dict(assignment.boundary_fit)
    return payload


__all__ = ["BlockAssignment", "block_assignment_payload"]
