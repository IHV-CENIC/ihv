"""Search polygon interiors for stable label anchors.

This module owns edge-distance scoring, polylabel approximation, and sampled clamping. Its
containment and distance primitives come from :mod:`common.values.planar_polygon`.
"""

from __future__ import annotations

import math

from common.values.planar_polygon import (
    bounds_center,
    coordinate_bounds,
    point_in_polygon,
    point_segment_distance,
)

_SearchCell = tuple[float, float, float, float]


def point_to_polygon_signed_distance(
    lon: float,
    lat: float,
    polygon: list[tuple[float, float]],
) -> float:
    """Return signed distance from a point to the nearest polygon edge.

    Args:
        lon: Longitude of the point to assess.
        lat: Latitude of the point to assess.
        polygon: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        A positive distance for interior points and a negative distance for exterior points.
    """
    minimum_distance = math.inf
    for index, (start_lon, start_lat) in enumerate(polygon):
        end_lon, end_lat = polygon[(index + 1) % len(polygon)]
        minimum_distance = min(
            minimum_distance,
            point_segment_distance(lon, lat, start_lon, start_lat, end_lon, end_lat),
        )
    return minimum_distance if point_in_polygon(lon, lat, polygon) else -minimum_distance


def polylabel_point(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Approximate the interior point farthest from the edges of one polygon.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        A stable interior ``(longitude, latitude)`` point, or ``None`` for a degenerate ring.
    """
    min_lon, min_lat, max_lon, max_lat = coordinate_bounds(points)
    width = max_lon - min_lon
    height = max_lat - min_lat
    if width <= 0 or height <= 0:
        return None

    size = min(width, height)
    half = size / 2.0
    if half <= 0:
        return None

    cells = _initial_search_cells(points, min_lon, max_lon, min_lat, max_lat, size)
    best_lon, best_lat, best_distance = _best_initial_point(points, cells)
    best_lon, best_lat, best_distance = _refine_search_cells(
        points,
        cells,
        best_lon,
        best_lat,
        best_distance,
        precision=size / 200.0,
    )
    if best_distance <= 0:
        return None
    return best_lon, best_lat


def _initial_search_cells(
    points: list[tuple[float, float]],
    min_lon: float,
    max_lon: float,
    min_lat: float,
    max_lat: float,
    size: float,
) -> list[_SearchCell]:
    """Cover a polygon bounding box with the initial polylabel search cells."""
    half = size / 2.0
    cells: list[_SearchCell] = []
    x_coord = min_lon
    while x_coord < max_lon:
        y_coord = min_lat
        while y_coord < max_lat:
            center_lon = x_coord + half
            center_lat = y_coord + half
            distance = point_to_polygon_signed_distance(center_lon, center_lat, points)
            cells.append((center_lon, center_lat, half, distance))
            y_coord += size
        x_coord += size
    return cells


def _best_initial_point(
    points: list[tuple[float, float]],
    cells: list[_SearchCell],
) -> tuple[float, float, float]:
    """Select the best bounding-box center or initial search cell."""
    best_lon, best_lat = bounds_center(points)
    best_distance = point_to_polygon_signed_distance(best_lon, best_lat, points)
    for center_lon, center_lat, _, distance in cells:
        if distance > best_distance:
            best_lon, best_lat, best_distance = center_lon, center_lat, distance
    return best_lon, best_lat, best_distance


def _refine_search_cells(
    points: list[tuple[float, float]],
    cells: list[_SearchCell],
    best_lon: float,
    best_lat: float,
    best_distance: float,
    *,
    precision: float,
) -> tuple[float, float, float]:
    """Refine promising polylabel cells until their possible gain is below precision."""
    while cells:
        best_index = max(
            range(len(cells)),
            key=lambda index: cells[index][3] + cells[index][2] * math.sqrt(2),
        )
        center_lon, center_lat, half, distance = cells.pop(best_index)

        if distance > best_distance:
            best_lon, best_lat, best_distance = center_lon, center_lat, distance

        if (distance + half * math.sqrt(2)) - best_distance <= precision:
            continue

        next_half = half / 2.0
        for delta_lon in (-next_half, next_half):
            for delta_lat in (-next_half, next_half):
                next_lon = center_lon + delta_lon
                next_lat = center_lat + delta_lat
                next_distance = point_to_polygon_signed_distance(next_lon, next_lat, points)
                cells.append((next_lon, next_lat, next_half, next_distance))
    return best_lon, best_lat, best_distance


def nearest_inside_to_target(
    points: list[tuple[float, float]],
    target_lon: float,
    target_lat: float,
    *,
    sample_steps: int = 60,
) -> tuple[float, float]:
    """Clamp a target point to the nearest sampled point inside a polygon.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.
        target_lon: Requested anchor longitude.
        target_lat: Requested anchor latitude.
        sample_steps: Number of samples per bounding-box axis when clamping is necessary.

    Returns:
        The requested point when it is inside the polygon; otherwise the nearest sampled
        interior point, or the first polygon vertex if sampling finds no interior point.
    """
    if point_in_polygon(target_lon, target_lat, points):
        return target_lon, target_lat

    min_lon, min_lat, max_lon, max_lat = coordinate_bounds(points)
    best: tuple[float, float] | None = None
    best_distance = math.inf
    for lon_index in range(sample_steps + 1):
        lon = min_lon + (max_lon - min_lon) * lon_index / sample_steps
        for lat_index in range(sample_steps + 1):
            lat = min_lat + (max_lat - min_lat) * lat_index / sample_steps
            if not point_in_polygon(lon, lat, points):
                continue
            distance = (lon - target_lon) ** 2 + (lat - target_lat) ** 2
            if distance < best_distance:
                best_distance = distance
                best = (lon, lat)

    return best if best is not None else points[0]


__all__ = [
    "nearest_inside_to_target",
    "point_to_polygon_signed_distance",
    "polylabel_point",
]
