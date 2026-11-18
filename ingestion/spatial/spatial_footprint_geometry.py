"""Construct discontinuity-safe convex footprints from ordered GPS samples.

Endpoint filtering and discontinuity detection remain in
:mod:`ingestion.spatial.spatial_footprint_points`. This module owns the geometric conversion
from
those selected point segments into convex rings and GeoJSON polygons for both spatial records
and vineyard-boundary analysis.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ingestion.spatial.spatial_footprint_points import (
    select_capture_footprint_segments as _select_capture_footprint_segments,
)
from ingestion.spatial.spatial_kml import BlockPolygons, Coordinate


def build_convex_footprint_segments(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons | None = None,
    *,
    route_boundary_polygons: BlockPolygons | None = None,
) -> tuple[list[list[Coordinate]], dict[str, Any]]:
    """Build one convex ring per retained contiguous GPS segment.

    Args:
        points: Ordered longitude/latitude samples from one capture.
        block_polygons: Optional vineyard blocks used by endpoint filtering.
        route_boundary_polygons: Optional typed route boundaries whose unique evidence keeps
            a short disconnected segment from being discarded as incidental.

    Returns:
        Convex rings with at least three vertices and the point-filter diagnostics produced
        while selecting their source segments.
    """

    point_segments, point_filter = _select_capture_footprint_segments(
        points,
        block_polygons,
        route_boundary_polygons=route_boundary_polygons,
    )
    footprints = [
        footprint for segment in point_segments if len(footprint := _convex_hull(segment)) >= 3
    ]
    return footprints, point_filter


def convex_footprint_polygon(
    points: Sequence[Coordinate],
) -> dict[str, Any] | None:
    """Return discontinuity-safe GeoJSON convex-hull footprint geometry.

    Args:
        points: Ordered longitude/latitude samples from one capture.

    Returns:
        A GeoJSON Polygon or polygon GeometryCollection, or ``None`` when fewer than three
        usable points remain in every selected segment.
    """

    footprints, _ = build_convex_footprint_segments(points)
    return footprint_geojson(footprints) if footprints else None


def footprint_geojson(footprints: Sequence[Sequence[Coordinate]]) -> dict[str, Any]:
    """Serialize one or more open footprint rings as closed GeoJSON geometry.

    Args:
        footprints: Non-empty sequence of open polygon rings.

    Returns:
        A GeoJSON Polygon for one ring or a GeometryCollection of Polygons for multiple
        independently segmented rings. GeometryCollection keeps overlapping or nested
        segment hulls valid; GeoJSON MultiPolygon members may not overlap.
    """

    rings = [[list(point) for point in [*footprint, footprint[0]]] for footprint in footprints]
    if len(rings) == 1:
        return {"type": "Polygon", "coordinates": [rings[0]]}
    return {
        "type": "GeometryCollection",
        "geometries": [{"type": "Polygon", "coordinates": [ring]} for ring in rings],
    }


def _convex_hull(points: Sequence[Coordinate]) -> list[Coordinate]:
    """Return the counterclockwise monotonic-chain hull of unique points."""

    unique = sorted(set(points))
    if len(unique) < 3:
        return unique

    def cross(origin: Coordinate, first: Coordinate, second: Coordinate) -> float:
        """Return the signed turn formed by three points."""

        return (first[0] - origin[0]) * (second[1] - origin[1]) - (first[1] - origin[1]) * (
            second[0] - origin[0]
        )

    lower: list[Coordinate] = []
    for point in unique:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper: list[Coordinate] = []
    for point in reversed(unique):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return [*lower[:-1], *upper[:-1]]


__all__ = [
    "build_convex_footprint_segments",
    "convex_footprint_polygon",
    "footprint_geojson",
]
