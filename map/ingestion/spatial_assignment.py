"""Assign map-ingestion GPS evidence to vineyard boundary polygons.

The ingestion pipeline loads current boundaries from typed PostGIS rows, collects
point and footprint evidence, then delegates capture-specific decisions to the
direct footprint and point-policy owners.

Only the two assignment operations below are public; delegated geometry and
payload builders stay private to this orchestration owner.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence

from map.ingestion.spatial_assignment_outliers import (
    split_takeoff_landing_outlier_counts as _split_takeoff_landing_outlier_counts,
)
from map.ingestion.spatial_assignment_payload import (
    build_review_assignment as _build_review_assignment,
)
from map.ingestion.spatial_boundary_fit import (
    build_boundary_fit_analysis as _build_boundary_fit_analysis,
)
from map.ingestion.spatial_capture_context import (
    SpatialCaptureContext as _SpatialCaptureContext,
)
from map.ingestion.spatial_kml import Coordinate as _Coordinate
from map.ingestion.spatial_kml import SpatialBoundaryPolygons as _SpatialBoundaryPolygons
from map.ingestion.spatial_footprint_assignment import (
    build_footprint_assignment as _build_footprint_assignment,
)
from map.ingestion.spatial_point_assignment import (
    build_point_assignment as _build_point_assignment,
)
from map.ingestion.spatial_points import valid_lon_lat_points as _valid_lon_lat_points
from scripts.ihv_sorter.block_hit_summaries import (
    count_point_block_hits as _count_point_block_hits,
)
from scripts.ihv_sorter.block_polygon_lookup import (
    build_block_bounds as _build_block_bounds,
    blocks_for_point as _blocks_for_point,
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
        return _build_review_assignment(
            assignment_method="no_gps_points",
            point_count=0,
            unmatched_point_count=0,
            boundary_source=boundary_source,
            reason="no GPS points available for block assignment",
        )
    if not boundaries.vineyard_blocks and not boundaries.ugcs_route_boundaries:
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
    assignment_boundaries = context.applicable_boundaries(boundaries)
    if (
        not assignment_boundaries.vineyard_blocks
        and not assignment_boundaries.ugcs_route_boundaries
    ):
        return _build_review_assignment(
            assignment_method="missing_applicable_block_boundaries",
            point_count=len(valid_points),
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
            reason="no applicable block boundaries were loaded for this capture type",
        )

    block_bounds = _build_block_bounds(assignment_boundaries.vineyard_blocks)
    block_hits = _count_point_block_hits(
        valid_points,
        assignment_boundaries.vineyard_blocks,
        block_bounds,
        unmatched_label=None,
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
        not _blocks_for_point(
            point[0],
            point[1],
            assignment_boundaries.vineyard_blocks,
            block_bounds=block_bounds,
        )
        and not _blocks_for_point(
            point[0],
            point[1],
            assignment_boundaries.ugcs_route_boundaries,
            block_bounds=route_bounds,
        )
        for point in valid_points
    )
    boundary_fit = _build_boundary_fit_analysis(valid_points, assignment_boundaries)

    assignment_counts, ignored_block_counts = (
        _split_takeoff_landing_outlier_counts(block_counts, len(valid_points))
        if block_counts
        else ({}, {})
    )
    if use_footprint_assignment:
        footprint_assignment = _build_footprint_assignment(
            assignment_counts,
            route_boundary_counts,
            ignored_block_counts,
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            boundary_fit=boundary_fit,
        )
        if footprint_assignment is not None:
            return footprint_assignment

    if not block_counts and not route_boundary_counts:
        nearest = (
            _nearest_block_across_points(valid_points, assignment_boundaries.vineyard_blocks)
            if assignment_boundaries.vineyard_blocks
            else None
        )
        return _build_review_assignment(
            assignment_method="nearest_block_review",
            point_count=len(valid_points),
            unmatched_point_count=unmatched_count,
            boundary_source=boundary_source,
            reason="GPS points do not intersect any vineyard-block polygons",
            nearest_block=nearest,
            boundary_fit=boundary_fit,
        )
    return _build_point_assignment(
        assignment_counts,
        route_boundary_counts,
        ignored_block_counts,
        point_count=len(valid_points),
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
        boundary_fit=boundary_fit,
        capture_context=context,
    )


__all__ = ["assign_points_to_block", "candidate_block_id_for_assignment"]
