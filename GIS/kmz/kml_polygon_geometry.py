"""Parse KML polygon rings and provide reusable planar geometry primitives.

The sorter uses the containment and bounds helpers for named-block lookup. KMZ label placement
uses the same primitives to select stable interior anchors. Coordinates are handled as local
longitude/latitude planes because these helpers operate only on individual vineyard blocks.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from GIS.kmz.kml_tree_helpers import child_text, iter_kml_descendants
from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points


def coordinate_rings_from_element(element: ET.Element) -> list[list[tuple[float, float]]]:
    """Extract polygon-sized coordinate rings from a KML element subtree.

    Args:
        element: KML element whose descendants may contain ``coordinates`` nodes.

    Returns:
        Parsed ``(longitude, latitude)`` rings with at least three points. Malformed coordinate
        tokens are skipped by the shared coordinate parser.
    """
    rings: list[list[tuple[float, float]]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = parse_kml_coordinate_points(child.text or "")
        if len(points) >= 3:
            rings.append(points)
    return rings


def polygon_outer_rings(placemark: ET.Element) -> list[list[tuple[float, float]]]:
    """Extract usable ``LinearRing`` coordinate sequences from one KML placemark.

    Args:
        placemark: KML placemark whose descendants may contain polygon rings.

    Returns:
        Parsed longitude/latitude rings containing at least three coordinates. Malformed
        coordinate tokens are ignored by the shared coordinate parser.
    """
    rings: list[list[tuple[float, float]]] = []
    for linear_ring in iter_kml_descendants(placemark, "LinearRing"):
        points = parse_kml_coordinate_points(child_text(linear_ring, "coordinates"))
        if len(points) >= 3:
            rings.append(points)
    return rings


def polygon_bounds(polygon: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """Return the bounding box for one longitude/latitude polygon.

    Args:
        polygon: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        ``(min_lon, max_lon, min_lat, max_lat)`` for the supplied vertices.
    """
    lons = [lon for lon, _ in polygon]
    lats = [lat for _, lat in polygon]
    return (min(lons), max(lons), min(lats), max(lats))


def point_in_polygon(lon: float, lat: float, polygon: list[tuple[float, float]]) -> bool:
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
    min_lon, max_lon, min_lat, max_lat = polygon_bounds(points)
    return ((min_lon + max_lon) / 2.0, (min_lat + max_lat) / 2.0)


def polylabel_point(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Approximate the interior point farthest from the edges of one polygon.

    Args:
        points: Polygon vertices expressed as ``(longitude, latitude)`` tuples.

    Returns:
        A stable interior ``(longitude, latitude)`` point, or ``None`` for a degenerate ring.
    """
    min_lon, max_lon, min_lat, max_lat = polygon_bounds(points)
    width = max_lon - min_lon
    height = max_lat - min_lat
    if width <= 0 or height <= 0:
        return None

    size = min(width, height)
    half = size / 2.0
    if half <= 0:
        return None

    cells: list[tuple[float, float, float, float]] = []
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

    best_lon, best_lat = bounds_center(points)
    best_distance = point_to_polygon_signed_distance(best_lon, best_lat, points)
    for center_lon, center_lat, _, distance in cells:
        if distance > best_distance:
            best_lon, best_lat, best_distance = center_lon, center_lat, distance

    precision = size / 200.0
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

    if best_distance <= 0:
        return None
    return best_lon, best_lat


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

    min_lon, max_lon, min_lat, max_lat = polygon_bounds(points)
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
    "bounds_center",
    "coordinate_rings_from_element",
    "nearest_inside_to_target",
    "point_in_polygon",
    "point_segment_distance",
    "point_to_polygon_signed_distance",
    "polygon_bounds",
    "polygon_centroid",
    "polygon_outer_rings",
    "polygon_signed_area",
    "polylabel_point",
]
