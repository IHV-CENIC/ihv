"""Apply drone footprint-containment policy to spatial assignment evidence.

This owner converts precomputed point hits and boundary-fit analysis into the stable
assignment payload used by ingestion reports. Geometry collection and public assignment
orchestration remain in :mod:`ingestion.spatial_assignment`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Iterable, cast

from ingestion.spatial_assignment_payload import SpatialAssignmentEvidence
from ingestion.spatial_boundary_fit import boundary_fit_best_match
from ingestion.sorter.block_hit_summaries import ranked_block_counts


def build_footprint_assignment(
    evidence: SpatialAssignmentEvidence,
) -> dict[str, object] | None:
    """Build containment-first output from one capture's shared evidence.

    Args:
        evidence: Counts, source, outliers, and footprint evidence for this capture.

    Returns:
        A positive or review payload when footprint policy can decide. Return None when
        neither footprint nor point hits exist, so the caller can use nearest-block review.
    """
    if not evidence.boundary_fit:
        return _insufficient_footprint_assignment(evidence)
    contained_fields = _boundary_ids(evidence.boundary_fit, "contained_field_blocks")
    contained_routes = _boundary_ids(evidence.boundary_fit, "contained_route_boundaries")
    if len(contained_fields) == 1:
        block_id = contained_fields[0]
        best_fit = boundary_fit_best_match(evidence.boundary_fit, preferred_block_id=block_id)
        weak_identity_reason = _weak_contained_field_identity_reason(
            evidence, block_id, best_fit=best_fit
        )
        if weak_identity_reason:
            majority_block, majority_route = _strict_boundary_point_majority(evidence)
            return evidence.review(
                assignment_method="contained_field_low_identity",
                reason=(
                    f"GPS footprint contains field {block_id}, but fewer than half of capture "
                    f"points support that field {weak_identity_reason}"
                ),
                suggested_block_id=majority_block,
                suggested_route_boundary_id=majority_route,
                best_fit=best_fit,
            )
        return evidence.block(
            block_id=block_id,
            best_fit=best_fit,
            assignment_method="gps_footprint_contains_field_block",
            assignment_confidence="high"
            if (best_fit or {}).get("identity_confidence") == "high"
            else "medium",
        )
    if contained_fields:
        return _multi_field_review_assignment(evidence, contained_fields, contained_routes)
    if contained_routes:
        best_fit = boundary_fit_best_match(evidence.boundary_fit, prefer_route=True)
        route_boundary_id = str(
            (best_fit or {}).get("route_boundary_id") or contained_routes[0]
        )
        return evidence.route(
            route_boundary_id=route_boundary_id,
            best_fit=best_fit,
            assignment_method="gps_footprint_contains_route_boundary",
        )
    return _partial_coverage_review_assignment(evidence)


def _insufficient_footprint_assignment(
    evidence: SpatialAssignmentEvidence,
) -> dict[str, object] | None:
    """Build review evidence for point hits that cannot form a footprint."""
    ranked_blocks = ranked_block_counts(evidence.block_counts)
    ranked_routes = ranked_block_counts(evidence.route_boundary_counts)
    if not ranked_blocks and (not ranked_routes):
        return None
    return evidence.review(
        assignment_method="insufficient_gps_footprint",
        reason=(
            "at least three non-collinear GPS points are required for "
            "capture-footprint boundary matching"
        ),
        suggested_block_id=ranked_blocks[0][0] if ranked_blocks else None,
        suggested_route_boundary_id=ranked_routes[0][0] if not ranked_blocks else None,
    )


def _multi_field_review_assignment(
    evidence: SpatialAssignmentEvidence,
    contained_fields: list[str],
    contained_routes: list[str],
) -> dict[str, object]:
    """Build review evidence for a footprint containing multiple field blocks."""
    # This branch follows the nonempty footprint gate in build_footprint_assignment.
    boundary_fit = cast(Mapping[str, object], evidence.boundary_fit)
    connected = bool(boundary_fit.get("contained_field_blocks_connected"))
    prefer_route = connected and bool(contained_routes)
    best_fit = boundary_fit_best_match(evidence.boundary_fit, prefer_route=prefer_route)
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
    return evidence.review(
        assignment_method="multi_block_boundary_containment",
        reason=reason,
        suggested_block_id=suggested_block,
        suggested_route_boundary_id=suggested_route,
        best_fit=best_fit,
    )


def _partial_coverage_review_assignment(
    evidence: SpatialAssignmentEvidence,
) -> dict[str, object]:
    """Build review evidence when a footprint contains no complete boundary."""
    majority_block, majority_route = _strict_boundary_point_majority(evidence)
    ranked_blocks = ranked_block_counts(evidence.block_counts)
    preferred_block = majority_block or (
        ranked_blocks[0][0] if ranked_blocks and majority_route is None else None
    )
    best_fit = boundary_fit_best_match(
        evidence.boundary_fit,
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
    return evidence.review(
        assignment_method="partial_boundary_coverage",
        reason=reason,
        suggested_block_id=majority_block,
        suggested_route_boundary_id=majority_route,
        best_fit=best_fit,
    )


def _weak_contained_field_identity_reason(
    evidence: SpatialAssignmentEvidence,
    block_id: str,
    *,
    best_fit: Mapping[str, object] | None,
) -> str | None:
    """Explain when low-identity containment is unsafe to auto-route."""
    if evidence.point_count <= 0 or not isinstance(best_fit, Mapping):
        return None
    identity_ratio = float(cast(Any, best_fit.get("identity_ratio") or 0.0))
    if str(best_fit.get("block_id") or "") != block_id or identity_ratio >= 0.5:
        return None
    ranked_routes = ranked_block_counts(evidence.route_boundary_counts)
    if ranked_routes and ranked_routes[0][1] / evidence.point_count >= 0.75:
        return "while a route boundary dominates"
    # This helper is called only after the nonempty footprint gate.
    boundary_fit = cast(Mapping[str, object], evidence.boundary_fit)
    if int(cast(Any, boundary_fit.get("footprint_segment_count") or 1)) > 1:
        return "and the capture has multiple disconnected GPS segments"
    return None


def _strict_boundary_point_majority(
    evidence: SpatialAssignmentEvidence,
) -> tuple[str | None, str | None]:
    """Return a strict field majority, else a separately typed route majority."""
    for counts, route_category in (
        (evidence.block_counts, False),
        (evidence.route_boundary_counts, True),
    ):
        ranked = ranked_block_counts(counts)
        if ranked and ranked[0][1] * 2 > evidence.point_count:
            if route_category:
                return (None, ranked[0][0])
            return (ranked[0][0], None)
    return (None, None)


def _boundary_ids(boundary_fit: Mapping[str, object], key: str) -> list[str]:
    """Return nonblank boundary identifiers from one fit-analysis field."""
    return [
        str(value)
        for value in cast(Iterable[object], boundary_fit.get(key) or [])
        if str(value).strip()
    ]


__all__ = ["build_footprint_assignment"]
