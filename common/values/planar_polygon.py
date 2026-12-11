"""Planar polygon geometry for local longitude and latitude coordinates."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
import math


def coordinate_bounds(
    points: Iterable[tuple[float, float]],
) -> tuple[float, float, float, float]:
    """Return GeoJSON-ordered bounds for longitude/latitude points.

    Args:
        points: Longitude/latitude coordinates.

    Returns:
        ``(min_lon, min_lat, max_lon, max_lat)`` for the supplied coordinates.

    Raises:
        ValueError: If no coordinates are supplied.
    """
    coordinates = list(points)
    lons = [lon for lon, _ in coordinates]
    lats = [lat for _, lat in coordinates]
    return (min(lons), min(lats), max(lons), max(lats))


def point_in_polygon(lon: float, lat: float, polygon: Sequence[tuple[float, float]]) -> bool:
    """Return whether a point lies inside a polygon using ray casting.

    Args:
        lon: Longitude of the candidate point.
        lat: Latitude of the candidate point.
        polygon: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        ``True`` when the point is in the polygon's interior.
    """
    inside = False
    previous_index = len(polygon) - 1
    for index, (current_lon, current_lat) in enumerate(polygon):
        previous_lon, previous_lat = polygon[previous_index]
        intersects = ((current_lat > lat) != (previous_lat > lat)) and (
            lon
            < (previous_lon - current_lon)
            * (lat - current_lat)
            / ((previous_lat - current_lat) if (previous_lat - current_lat) else 1e-12)
            + current_lon
        )
        if intersects:
            inside = not inside
        previous_index = index
    return inside


def polygon_signed_area(points: list[tuple[float, float]]) -> float:
    """Return the signed planar area of a polygon ring.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        Signed shoelace area, or ``0.0`` when fewer than three points are supplied.
    """
    if len(points) < 3:
        return 0.0
    area = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def point_segment_distance(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    """Return the Euclidean distance from a point to one line segment.

    Args:
        px: Point x coordinate.
        py: Point y coordinate.
        ax: First segment endpoint x coordinate.
        ay: First segment endpoint y coordinate.
        bx: Second segment endpoint x coordinate.
        by: Second segment endpoint y coordinate.

    Returns:
        The shortest planar distance to the segment, including its endpoints.
    """
    dx = bx - ax
    dy = by - ay
    if abs(dx) < 1e-15 and abs(dy) < 1e-15:
        return math.hypot(px - ax, py - ay)
    position = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    position = max(0.0, min(1.0, position))
    closest_x = ax + position * dx
    closest_y = ay + position * dy
    return math.hypot(px - closest_x, py - closest_y)


def polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Return a polygon centroid when its signed area is non-degenerate.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        The centroid as ``(longitude, latitude)``, or ``None`` for degenerate rings.
    """
    if len(points) < 3:
        return None
    area = polygon_signed_area(points)
    if abs(area) < 1e-12:
        return None
    centroid_lon = 0.0
    centroid_lat = 0.0
    for index, (lon, lat) in enumerate(points):
        next_lon, next_lat = points[(index + 1) % len(points)]
        cross = lon * next_lat - next_lon * lat
        centroid_lon += (lon + next_lon) * cross
        centroid_lat += (lat + next_lat) * cross
    factor = 1.0 / (6.0 * area)
    return (centroid_lon * factor, centroid_lat * factor)


def bounds_center(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Return the center point of a polygon's bounding box.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        Bounding-box center as ``(longitude, latitude)``.
    """
    min_lon, min_lat, max_lon, max_lat = coordinate_bounds(points)
    return ((min_lon + max_lon) / 2.0, (min_lat + max_lat) / 2.0)


__all__ = [
    "bounds_center",
    "coordinate_bounds",
    "point_in_polygon",
    "point_segment_distance",
    "polygon_centroid",
    "polygon_signed_area",
]
