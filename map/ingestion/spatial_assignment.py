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

    if not block_counts:
        nearest = _nearest_block_across_points(valid_points, assignment_polygons)
        return _build_review_assignment(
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
        )
    if len(ranked) > 1 and _is_i360_row_video(context) and top_count * 2 > len(valid_points):
        return _build_block_assignment(
            block_id=top_block,
            point_count=len(valid_points),
            block_counts=assignment_counts,
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            best_fit=best_fit,
            ignored_block_counts=ignored_block_counts,
            assignment_method="i360_majority_gps_polygon_intersection",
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
        )

    return _build_block_assignment(
        block_id=top_block,
        point_count=len(valid_points),
        block_counts={top_block: top_count},
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
        best_fit=best_fit,
        ignored_block_counts=ignored_block_counts,
    )


def _is_i360_row_video(context: _SpatialCaptureContext) -> bool:
    """Return whether the capture uses the I360 majority-hit assignment policy."""

    return str(context.asset_class or "") == "i360_row_video" and str(
        context.modality or ""
    ) in {"360", "i360"}


__all__ = ["assign_points_to_block", "candidate_block_id_for_assignment"]
