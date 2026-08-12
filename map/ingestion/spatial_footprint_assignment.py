"""Apply drone footprint-containment policy to spatial assignment evidence.

This owner converts precomputed point hits and boundary-fit analysis into the stable
assignment payload used by ingestion reports. Geometry collection and public assignment
orchestration remain in :mod:`map.ingestion.spatial_assignment`.
"""

from __future__ import annotations

from collections.abc import Mapping

from map.ingestion.spatial_assignment_payload import (
    build_block_assignment,
    build_review_assignment,
    build_route_boundary_assignment,
)
from map.ingestion.spatial_boundary_fit import boundary_fit_best_match
from map.ingestion.spatial_route_boundaries import is_route_boundary
from scripts.ihv_sorter.block_hit_summaries import ranked_block_counts


def build_footprint_assignment(
    block_counts: Mapping[str, int],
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
        ignored_block_counts: Endpoint outlier counts excluded from assignment policy.
        point_count: Total number of valid GPS points considered.
        unmatched_point_count: Valid points outside every applicable boundary.
        boundary_source: Optional KML/KMZ source path included in the payload.
        boundary_fit: Precomputed footprint containment and overlap evidence.

    Returns:
        A positive or review assignment when footprint policy can decide the capture.
        ``None`` only when no footprint and no point hits exist, allowing the caller to
        produce nearest-boundary review evidence.
    """

    if not boundary_fit:
        return _insufficient_footprint_assignment(
            block_counts,
            ignored_block_counts,
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
        )

    contained_fields = _boundary_ids(boundary_fit, "contained_field_blocks")
    contained_routes = _boundary_ids(boundary_fit, "contained_route_boundaries")
    if len(contained_fields) == 1:
        block_id = contained_fields[0]
        return build_block_assignment(
            block_id=block_id,
            point_count=point_count,
            block_counts=block_counts,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            best_fit=boundary_fit_best_match(
                boundary_fit,
                preferred_block_id=block_id,
            ),
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_field_block",
            assignment_confidence="high",
        )
    if contained_fields:
        return _multi_field_review_assignment(
            contained_fields,
            contained_routes,
            block_counts,
            ignored_block_counts,
            point_count=point_count,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            boundary_fit=boundary_fit,
        )
    if contained_routes:
        best_fit = boundary_fit_best_match(boundary_fit, prefer_route=True)
        block_id = str((best_fit or {}).get("block_id") or contained_routes[0])
        return build_route_boundary_assignment(
            route_boundary_id=block_id,
            point_count=point_count,
            block_counts=block_counts,
            unmatched_point_count=unmatched_point_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_route_boundary",
        )
    return _partial_coverage_review_assignment(
        block_counts,
        ignored_block_counts,
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        boundary_fit=boundary_fit,
    )


def _insufficient_footprint_assignment(
    block_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
) -> dict[str, object] | None:
    """Build review evidence for point hits that cannot form a footprint."""

    ranked = ranked_block_counts(block_counts)
    if not ranked:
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
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=ranked[0][0],
    )


def _multi_field_review_assignment(
    contained_fields: list[str],
    contained_routes: list[str],
    block_counts: Mapping[str, int],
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
    suggested = str((best_fit or {}).get("block_id") or "") or contained_fields[0]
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
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=suggested,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
    )


def _partial_coverage_review_assignment(
    block_counts: Mapping[str, int],
    ignored_block_counts: Mapping[str, int],
    *,
    point_count: int,
    unmatched_point_count: int,
    boundary_source: str | None,
    boundary_fit: Mapping[str, object],
) -> dict[str, object]:
    """Build review evidence when a footprint contains no complete boundary."""

    majority_block = _strict_boundary_point_majority(block_counts, point_count)
    best_fit = (
        boundary_fit_best_match(
            boundary_fit,
            preferred_block_id=majority_block,
        )
        if majority_block
        else None
    )
    reason = (
        "GPS footprint does not fully contain a field or UgCS route boundary; "
        f"strict GPS point majority supports incomplete {majority_block} coverage"
        if majority_block
        else (
            "GPS footprint does not fully contain a field or UgCS route boundary "
            "and no field has a strict GPS point majority"
        )
    )
    return build_review_assignment(
        assignment_method="partial_boundary_coverage",
        point_count=point_count,
        unmatched_point_count=unmatched_point_count,
        boundary_source=boundary_source,
        reason=reason,
        block_counts=block_counts,
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=majority_block,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
    )


def _strict_boundary_point_majority(
    block_counts: Mapping[str, int],
    point_count: int,
) -> str | None:
    """Return a strict field majority, or a route majority when no field qualifies."""

    for route_boundary in (False, True):
        ranked = sorted(
            (
                (str(block_id), int(count))
                for block_id, count in block_counts.items()
                if int(count) > 0 and is_route_boundary(str(block_id)) is route_boundary
            ),
            key=lambda item: (-item[1], item[0]),
        )
        if ranked and ranked[0][1] * 2 > point_count:
            return ranked[0][0]
    return None


def _boundary_ids(boundary_fit: Mapping[str, object], key: str) -> list[str]:
    """Return nonblank boundary identifiers from one fit-analysis field."""

    return [str(value) for value in boundary_fit.get(key) or [] if str(value).strip()]


__all__ = ["build_footprint_assignment"]
