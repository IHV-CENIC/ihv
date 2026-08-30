"""Compute interior anchors and guide lines for KMZ block-label placement.

Generic KML polygon parsing and planar geometry live in
:mod:`GIS.kmz.kml_polygon_geometry`, while interior search lives in
:mod:`GIS.kmz.polygon_interior_search`. This module owns only label-specific placement policy.
"""

from __future__ import annotations

import math

from GIS.kmz.kml_polygon_geometry import (
    bounds_center,
    coordinate_bounds,
    point_in_polygon,
    polygon_centroid,
)
from GIS.kmz.polygon_interior_search import nearest_inside_to_target, polylabel_point


def line_endpoints_within_polygon(
    points: list[tuple[float, float]],
    center_lon: float,
    center_lat: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Return label guide-line endpoints clipped to a polygon's interior.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.
        center_lon: Longitude of the selected label anchor.
        center_lat: Latitude of the selected label anchor.

    Returns:
        Interior endpoints along the polygon's major axis, or ``None`` when the shape cannot
        produce a usable guide line.
    """
    if len(points) < 3:
        return None

    unit_lon, unit_lat, _ = major_axis_unit(points)

    min_lon, min_lat, max_lon, max_lat = coordinate_bounds(points)
    extent = math.hypot(max_lon - min_lon, max_lat - min_lat)
    if extent <= 0:
        return None

    def march(sign: int) -> tuple[float, float] | None:
        """March along the major axis in the given direction to find the polygon edge."""
        best: tuple[float, float] | None = None
        steps = 240
        for index in range(steps + 1):
            dist = extent * index / steps
            lon = center_lon + sign * unit_lon * dist
            lat = center_lat + sign * unit_lat * dist
            if point_in_polygon(lon, lat, points):
                best = (lon, lat)
            elif best is not None:
                break
        return best

    start = march(-1)
    end = march(1)
    if start is None or end is None:
        return None
    return start, end


def major_axis_unit(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Return the major-axis unit vector and projection span for a polygon ring.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        ``(longitude_unit, latitude_unit, projection_span)``. Degenerate rings use an eastward
        unit vector with zero span.
    """
    unique_points = points[:-1] if len(points) > 1 and points[0] == points[-1] else points
    if len(unique_points) < 2:
        return 1.0, 0.0, 0.0

    cx = sum(lon for lon, _ in unique_points) / len(unique_points)
    cy = sum(lat for _, lat in unique_points) / len(unique_points)
    cov_xx = 0.0
    cov_xy = 0.0
    cov_yy = 0.0
    for lon, lat in unique_points:
        dx = lon - cx
        dy = lat - cy
        cov_xx += dx * dx
        cov_xy += dx * dy
        cov_yy += dy * dy

    theta = 0.5 * math.atan2(2.0 * cov_xy, cov_xx - cov_yy)
    ux = math.cos(theta)
    uy = math.sin(theta)

    projections = [lon * ux + lat * uy for lon, lat in unique_points]
    span = max(projections) - min(projections)
    return ux, uy, span


def best_interior_point(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Choose a stable interior anchor point for one block label.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        A point inside the polygon when sampling can find one, falling back to the first vertex
        for degenerate input.
    """
    polylabel = polylabel_point(points)
    if polylabel is not None:
        return polylabel

    centroid = polygon_centroid(points)
    if centroid is not None and point_in_polygon(centroid[0], centroid[1], points):
        return centroid

    center = bounds_center(points)
    if point_in_polygon(center[0], center[1], points):
        return center

    return nearest_inside_to_target(points, center[0], center[1], sample_steps=40)
