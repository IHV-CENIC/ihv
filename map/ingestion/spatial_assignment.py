"""Assign map-ingestion GPS evidence to vineyard boundary polygons.

The ingestion pipeline loads block boundaries from KML or KMZ files, then uses
the sorter-owned geometry helpers to keep point-in-polygon and nearest-block
behavior consistent between standalone sorting and map report enrichment.

Only the two assignment operations below are public; delegated geometry and
payload builders stay private to this orchestration owner.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence

from map.ingestion.spatial_assignment_outliers import (
    split_takeoff_landing_outlier_counts as _split_takeoff_landing_outlier_counts,
)
from map.ingestion.spatial_assignment_payload import (
    build_block_assignment as _build_block_assignment,
    build_review_assignment as _build_review_assignment,
)
from map.ingestion.spatial_best_fit import (
    best_fit_suggestion as _best_fit_suggestion,
    build_best_fit_analysis as _build_best_fit_analysis,
    is_weak_route_boundary_best_fit as _is_weak_route_boundary_best_fit,
)
from map.ingestion.spatial_boundary_fit import (
    boundary_fit_best_match as _boundary_fit_best_match,
    build_boundary_fit_analysis as _build_boundary_fit_analysis,
)
from map.ingestion.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.spatial_kml import Coordinate as _Coordinate
from map.ingestion.spatial_points import valid_lon_lat_points as _valid_lon_lat_points
from map.ingestion.spatial_route_boundaries import is_route_boundary as _is_route_boundary
from scripts.ihv_sorter.kml_blocks import (
    build_block_bounds as _build_block_bounds,
    count_point_block_hits as _count_point_block_hits,
    ranked_block_counts as _ranked_block_counts,
)
from scripts.ihv_sorter.kml_distance import (
    nearest_block_across_points as _nearest_block_across_points,
)

_AUTO_SORT_ASSIGNMENT_CONFIDENCES = frozenset({"high", "medium"})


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
    if block and _is_route_boundary(block):
        return None
    if block and _is_weak_route_boundary_best_fit(spatial_assignment.get("best_fit"), block):
        return None
    return block or None


def assign_points_to_block(
    points: _Sequence[_Coordinate],
    block_polygons: _BlockPolygons,
    *,
    boundary_source: str | None = None,
    capture_context: _SpatialCaptureContext | None = None,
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
        capture_context: Optional capture type metadata used to scope
            source-specific route boundaries.

    Returns:
        JSON-compatible assignment payload consumed by sorting candidates,
        review queues, and spatial classification reports.
    """

    valid_points = _valid_lon_lat_points(points)
    if not valid_points:
        return _build_review_assignment(
            assignment_method="no_gps_points",
            point_count=0,
            unmatched_point_count=0,
            boundary_source=boundary_source,
            reason="no GPS points available for block assignment",
        )
    if not block_polygons:
        return _build_review_assignment(
            assignment_method="missing_block_boundaries",
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
            reason="block boundaries were not loaded",
        )

    context = capture_context or _SpatialCaptureContext()
    use_footprint_assignment = (
        capture_context is not None and not context.requires_single_block()
    )
    assignment_polygons = context.applicable_polygons(block_polygons)
    if not assignment_polygons:
        return _build_review_assignment(
            assignment_method="missing_applicable_block_boundaries",
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
            reason="no applicable block boundaries were loaded for this capture type",
        )

    block_bounds = _build_block_bounds(assignment_polygons)
    point_hits = _count_point_block_hits(
        valid_points,
        assignment_polygons,
        block_bounds,
        unmatched_label=None,
    )
    block_counts = point_hits.block_counts
    unmatched_count = point_hits.unmatched_point_count
    boundary_fit = _build_boundary_fit_analysis(valid_points, assignment_polygons)

    if not block_counts:
        if use_footprint_assignment:
            footprint_assignment = _drone_footprint_assignment(
                {},
                {},
                point_count=len(valid_points),
                unmatched_count=unmatched_count,
                boundary_source=boundary_source,
                boundary_fit=boundary_fit,
            )
            if footprint_assignment is not None:
                return footprint_assignment
        nearest = _nearest_block_across_points(valid_points, assignment_polygons)
        return _build_review_assignment(
            assignment_method="nearest_block_review",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points do not intersect any block polygons",
            nearest_block=nearest,
            boundary_fit=boundary_fit,
        )

    assignment_counts, ignored_block_counts = _split_takeoff_landing_outlier_counts(
        block_counts,
        len(valid_points),
    )
    if use_footprint_assignment:
        footprint_assignment = _drone_footprint_assignment(
            assignment_counts,
            ignored_block_counts,
            point_count=len(valid_points),
            unmatched_count=unmatched_count,
            boundary_source=boundary_source,
            boundary_fit=boundary_fit,
        )
        if footprint_assignment is not None:
            return footprint_assignment
        ranked = _ranked_block_counts(assignment_counts)
        suggested_block = ranked[0][0] if ranked else None
        return _build_review_assignment(
            assignment_method="insufficient_gps_footprint",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason=(
                "at least three non-collinear GPS points are required for "
                "capture-footprint boundary matching"
            ),
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            boundary_fit=boundary_fit,
        )

    best_fit = _build_best_fit_analysis(assignment_counts, len(valid_points))
    ranked = _ranked_block_counts(assignment_counts)
    top_block, top_count = ranked[0]
    suggested_block = _best_fit_suggestion(best_fit, top_block)
    if _is_weak_route_boundary_best_fit(best_fit, top_block):
        return _build_review_assignment(
            assignment_method="weak_route_boundary_fit",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="route-boundary GPS fit is too weak for automated sorting",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if len(ranked) > 1 and ranked[1][1] == top_count:
        return _build_review_assignment(
            assignment_method="tied_gps_block_counts",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points tie across multiple block assignments",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if (
        len(ranked) > 1
        and context.requires_single_block()
        and top_count * 2 > len(valid_points)
    ):
        return _build_block_assignment(
            block_id=top_block,
            point_count=len(valid_points),
            block_counts=assignment_counts,
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method=_single_block_majority_method(context),
        )
    if len(ranked) > 1:
        return _build_review_assignment(
            assignment_method="multi_block_gps_intersection",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points intersect multiple blocks",
            block_counts=assignment_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested_block,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )

    return _build_block_assignment(
        block_id=top_block,
        point_count=len(valid_points),
        block_counts={top_block: top_count},
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
        best_fit=best_fit,
        ignored_block_counts=ignored_block_counts,
        boundary_fit=boundary_fit,
    )


def _drone_footprint_assignment(
    block_counts: _Mapping[str, int],
    ignored_block_counts: _Mapping[str, int],
    *,
    point_count: int,
    unmatched_count: int,
    boundary_source: str | None,
    boundary_fit: _Mapping[str, object] | None,
) -> dict[str, object] | None:
    """Return a containment-first drone assignment when a footprint exists."""

    if not boundary_fit:
        return None
    contained_fields = [
        str(value)
        for value in boundary_fit.get("contained_field_blocks") or []
        if str(value).strip()
    ]
    contained_routes = [
        str(value)
        for value in boundary_fit.get("contained_route_boundaries") or []
        if str(value).strip()
    ]
    if len(contained_fields) == 1:
        block_id = contained_fields[0]
        return _build_block_assignment(
            block_id=block_id,
            point_count=point_count,
            block_counts=block_counts,
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            best_fit=_boundary_fit_best_match(
                boundary_fit,
                preferred_block_id=block_id,
            ),
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_field_block",
            assignment_confidence="high",
        )
    if contained_fields:
        connected = bool(boundary_fit.get("contained_field_blocks_connected"))
        prefer_route = len(contained_fields) > 1 and connected and bool(contained_routes)
        best_fit = _boundary_fit_best_match(boundary_fit, prefer_route=prefer_route)
        suggested = str((best_fit or {}).get("block_id") or "") or contained_fields[0]
        reason = (
            "GPS footprint contains physically nonadjacent field blocks"
            if len(contained_fields) > 1 and not connected
            else "GPS footprint contains or overlaps multiple field blocks"
        )
        return _build_review_assignment(
            assignment_method="multi_block_boundary_containment",
            point_count=point_count,
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason=reason,
            block_counts=block_counts,
            ignored_block_counts=ignored_block_counts,
            suggested_block_id=suggested,
            best_fit=best_fit,
            boundary_fit=boundary_fit,
        )
    if contained_routes:
        best_fit = _boundary_fit_best_match(boundary_fit, prefer_route=True)
        block_id = str((best_fit or {}).get("block_id") or contained_routes[0])
        return _build_block_assignment(
            block_id=block_id,
            point_count=point_count,
            block_counts=block_counts,
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            boundary_fit=boundary_fit,
            assignment_method="gps_footprint_contains_route_boundary",
            assignment_confidence="high",
        )
    majority_block = _strict_field_point_majority(block_counts, point_count)
    best_fit = (
        _boundary_fit_best_match(
            boundary_fit,
            preferred_block_id=majority_block,
        )
        if majority_block
        else None
    )
    return _build_review_assignment(
        assignment_method="partial_boundary_coverage",
        point_count=point_count,
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
        reason=(
            "GPS footprint does not fully contain a field or UgCS route boundary; "
            f"strict GPS point majority supports incomplete {majority_block} coverage"
            if majority_block
            else (
                "GPS footprint does not fully contain a field or UgCS route boundary "
                "and no field has a strict GPS point majority"
            )
        ),
        block_counts=block_counts,
        ignored_block_counts=ignored_block_counts,
        suggested_block_id=majority_block,
        best_fit=best_fit,
        boundary_fit=boundary_fit,
    )


def _strict_field_point_majority(
    block_counts: _Mapping[str, int],
    point_count: int,
) -> str | None:
    """Return the preferred boundary containing more than half of all samples.

    Field blocks win over overlapping UgCS route boundaries.  A route majority
    is retained only when no field itself has a strict majority, so incomplete
    route flights remain visible without becoming an automated block move.
    """

    ranked = sorted(
        (
            (str(block_id), int(count))
            for block_id, count in block_counts.items()
            if int(count) > 0 and not _is_route_boundary(str(block_id))
        ),
        key=lambda item: (-item[1], item[0]),
    )
    if ranked and ranked[0][1] * 2 > point_count:
        return ranked[0][0]
    ranked_routes = sorted(
        (
            (str(block_id), int(count))
            for block_id, count in block_counts.items()
            if int(count) > 0 and _is_route_boundary(str(block_id))
        ),
        key=lambda item: (-item[1], item[0]),
    )
    if ranked_routes and ranked_routes[0][1] * 2 > point_count:
        return ranked_routes[0][0]
    return None


def _single_block_majority_method(context: _SpatialCaptureContext) -> str:
    """Return the source-specific strict-majority assignment method label."""

    if str(context.asset_class or "") == "i360_row_video":
        return "i360_majority_gps_polygon_intersection"
    return "single_block_source_majority_gps_polygon_intersection"


__all__ = ["assign_points_to_block", "candidate_block_id_for_assignment"]
