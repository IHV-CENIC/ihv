"""Apply drone footprint-containment policy to spatial assignment evidence.

This owner converts precomputed point hits and boundary-fit analysis into the stable
assignment payload used by ingestion reports. Geometry collection and public assignment
orchestration remain in :mod:`map.ingestion.spatial_assignment`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Iterable, cast

from map.ingestion.spatial_assignment_payload import (
    build_block_assignment,
    build_review_assignment,
    build_route_boundary_assignment,
)
from map.ingestion.spatial_boundary_fit import boundary_fit_best_match
from scripts.ihv_sorter.block_hit_summaries import ranked_block_counts


def build_footprint_assignment(
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    boundary_fit: Mapping[str, object] | None,
) -> dict[str, object] | None:
    """Build the containment-first assignment for a drone capture footprint.

    Args:
        block_counts: Point-in-polygon counts retained after endpoint outlier filtering.
        route_boundary_counts: UgCS envelope point counts retained as separate evidence.
        ignored_block_counts: Endpoint outlier counts excluded from assignment policy.
        point_count: Total number of valid GPS points considered.
        unmatched_point_count: Valid points outside every applicable boundary.
        boundary_source: Optional typed boundary source identifier included in the payload.
        boundary_fit: Precomputed footprint containment and overlap evidence.

    Returns:
        A positive or review assignment when footprint policy can decide the capture.
        ``None`` only when no footprint and no point hits exist, allowing the caller to
        produce nearest-boundary review evidence.
    """

    if not boundary_fit:
        return _insufficient_footprint_assignment(
            block_counts,
            route_boundary_counts,
            ignored_block_counts,
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
        )

    contained_fields = _boundary_ids(boundary_fit, "contained_field_blocks")
    contained_routes = _boundary_ids(boundary_fit, "contained_route_boundaries")
    if len(contained_fields) == 1:
        block_id = contained_fields[0]
        best_fit = boundary_fit_best_match(
            boundary_fit,
            preferred_block_id=block_id,
        )
        weak_identity_reason = _weak_contained_field_identity_reason(
            block_id,
            route_boundary_counts,
            point_count=point_count,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
        if weak_identity_reason:
            majority_block, majority_route = _strict_boundary_point_majority(
                block_counts,
                route_boundary_counts,
                point_count,
            )
            return build_review_assignment(
                assignment_method="contained_field_low_identity",
                point_count=point_count,
                unmatched_point_count=unmatched_point_count,
                boundary_source=boundary_source,
                reason=(
                    f"GPS footprint contains field {block_id}, but fewer than half of capture "
                    f"points support that field {weak_identity_reason}"
                ),
                block_counts=block_counts,
                route_boundary_counts=route_boundary_counts,
                ignored_block_counts=ignored_block_counts,
                suggested_block_id=majority_block,
                suggested_route_boundary_id=majority_route,
                best_fit=best_fit,
                boundary_fit=boundary_fit,
            )
        return build_block_assignment(
            block_id=block_id,
            point_count=point_count,
            block_counts=block_counts,
            route_boundary_counts=route_boundary_counts,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_field_block",
            assignment_confidence=(
                "high" if (best_fit or {}).get("identity_confidence") == "high" else "medium"
            ),
        )
    if contained_fields:
        return _multi_field_review_assignment(
            contained_fields,
            contained_routes,
            block_counts,
            route_boundary_counts,
            ignored_block_counts,
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            boundary_fit=boundary_fit,
        )
    if contained_routes:
        best_fit = boundary_fit_best_match(boundary_fit, prefer_route=True)
        route_boundary_id = str(
            (best_fit or {}).get("route_boundary_id") or contained_routes[0]
        )
        return build_route_boundary_assignment(
            route_boundary_id=route_boundary_id,
            point_count=point_count,
            block_counts=block_counts,
            route_boundary_counts=route_boundary_counts,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_route_boundary",
        )
    return _partial_coverage_review_assignment(
        block_counts,
        route_boundary_counts,
        ignored_block_counts,
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        boundary_fit=boundary_fit,
    )


def _insufficient_footprint_assignment(
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
) -> dict[str, object] | None:
    """Build review evidence for point hits that cannot form a footprint."""

    ranked_blocks = ranked_block_counts(block_counts)
    ranked_routes = ranked_block_counts(route_boundary_counts)
    if not ranked_blocks and not ranked_routes:
        return None
    return build_review_assignment(
        assignment_method="insufficient_gps_footprint",
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        reason=(
            "at least three non-collinear GPS points are required for "
            "capture-footprint boundary matching"
        ),
        block_counts=block_counts,
        route_boundary_counts=route_boundary_counts,
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=ranked_blocks[0][0] if ranked_blocks else None,
        suggested_route_boundary_id=ranked_routes[0][0] if not ranked_blocks else None,
    )


def _multi_field_review_assignment(
    contained_fields: list[str],
    contained_routes: list[str],
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    boundary_fit: Mapping[str, object],
) -> dict[str, object]:
    """Build review evidence for a footprint containing multiple field blocks."""

    connected = bool(boundary_fit.get("contained_field_blocks_connected"))
    prefer_route = connected and bool(contained_routes)
    best_fit = boundary_fit_best_match(boundary_fit, prefer_route=prefer_route)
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
    return build_review_assignment(
        assignment_method="multi_block_boundary_containment",
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        reason=reason,
        block_counts=block_counts,
        route_boundary_counts=route_boundary_counts,
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=suggested_block,
        suggested_route_boundary_id=suggested_route,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
    )


def _partial_coverage_review_assignment(
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    boundary_fit: Mapping[str, object],
) -> dict[str, object]:
    """Build review evidence when a footprint contains no complete boundary."""

    majority_block, majority_route = _strict_boundary_point_majority(
        block_counts,
        route_boundary_counts,
        point_count,
    )
    ranked_blocks = ranked_block_counts(block_counts)
    preferred_block = majority_block or (
        ranked_blocks[0][0] if ranked_blocks and majority_route is None else None
    )
    best_fit = boundary_fit_best_match(
        boundary_fit,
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
    return build_review_assignment(
        assignment_method="partial_boundary_coverage",
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        reason=reason,
        block_counts=block_counts,
        route_boundary_counts=route_boundary_counts,
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=majority_block,
        suggested_route_boundary_id=majority_route,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
    )


def _weak_contained_field_identity_reason(
    block_id: str,
    route_boundary_counts: Mapping[str, int],
    *,
    point_count: int,
    best_fit: Mapping[str, object] | None,
    boundary_fit: Mapping[str, object],
) -> str | None:
    """Explain when low-identity containment is unsafe to auto-route."""

    if point_count <= 0 or not isinstance(best_fit, Mapping):
        return None
    identity_ratio = float(cast(Any, best_fit.get("identity_ratio") or 0.0))
    if str(best_fit.get("block_id") or "") != block_id or identity_ratio >= 0.5:
        return None
    ranked_routes = ranked_block_counts(route_boundary_counts)
    if ranked_routes and ranked_routes[0][1] / point_count >= 0.75:
        return "while a route boundary dominates"
    if int(cast(Any, boundary_fit.get("footprint_segment_count") or 1)) > 1:
        return "and the capture has multiple disconnected GPS segments"
    return None


def _strict_boundary_point_majority(
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    point_count: int,
) -> tuple[str | None, str | None]:
    """Return a strict field majority, else a separately typed route majority."""

    for counts, route_category in (
        (block_counts, False),
        (route_boundary_counts, True),
    ):
        ranked = ranked_block_counts(counts)
        if ranked and ranked[0][1] * 2 > point_count:
            if route_category:
                return None, ranked[0][0]
            return ranked[0][0], None
    return None, None


def _boundary_ids(boundary_fit: Mapping[str, object], key: str) -> list[str]:
    """Return nonblank boundary identifiers from one fit-analysis field."""

    return [
        str(value)
        for value in cast(Iterable[object], boundary_fit.get(key) or [])
        if str(value).strip()
    ]


__all__ = ["build_footprint_assignment"]
