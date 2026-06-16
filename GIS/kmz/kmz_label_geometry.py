"""Polygon geometry and interior-anchor helpers for KMZ block-label generation."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from GIS.kmz.kml_tree_helpers import child_text, iter_kml_descendants
from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points
from scripts.ihv_sorter.kml_blocks import point_in_polygon, polygon_bounds


def polygon_outer_rings(placemark: ET.Element) -> list[list[tuple[float, float]]]:
    """Return the outer polygon rings for one placemark."""
    rings: list[list[tuple[float, float]]] = []
    for linear_ring in iter_kml_descendants(placemark, "LinearRing"):
        points = parse_kml_coordinate_points(child_text(linear_ring, "coordinates"))
        if len(points) >= 3:
            rings.append(points)
    return rings


def polygon_signed_area(points: list[tuple[float, float]]) -> float:
    """Return the signed area of a polygon ring using the shoelace formula."""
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
    """Return the Euclidean distance from a point to a line segment."""
    dx = bx - ax
    dy = by - ay
    if abs(dx) < 1e-15 and abs(dy) < 1e-15:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    qx = ax + t * dx
    qy = ay + t * dy
    return math.hypot(px - qx, py - qy)


def point_to_polygon_signed_distance(
    lon: float,
    lat: float,
    polygon: list[tuple[float, float]],
) -> float:
    """Return positive distance inside a polygon and negative distance outside it."""
    min_dist = math.inf
    for index, (ax, ay) in enumerate(polygon):
        bx, by = polygon[(index + 1) % len(polygon)]
        min_dist = min(min_dist, point_segment_distance(lon, lat, ax, ay, bx, by))
    if point_in_polygon(lon, lat, polygon):
        return min_dist
    return -min_dist


def polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Return the centroid of a polygon ring when the area is non-degenerate."""
    if len(points) < 3:
        return None
    area = polygon_signed_area(points)
    if abs(area) < 1e-12:
        return None
    cx = 0.0
    cy = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        cross = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    factor = 1.0 / (6.0 * area)
    return (cx * factor, cy * factor)


def bounds_center(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Return the center point of a polygon ring's bounding box."""
    min_lon = min(lon for lon, _ in points)
    max_lon = max(lon for lon, _ in points)
    min_lat = min(lat for _, lat in points)
    max_lat = max(lat for _, lat in points)
    return ((min_lon + max_lon) / 2.0, (min_lat + max_lat) / 2.0)


def line_endpoints_within_polygon(
    points: list[tuple[float, float]],
    center_lon: float,
    center_lat: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Return label guide-line endpoints clipped to a polygon's interior."""
    unique_points = points[:-1] if len(points) > 1 and points[0] == points[-1] else points
    if len(unique_points) < 3:
        return None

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

    min_lon, max_lon, min_lat, max_lat = polygon_bounds(points)
    extent = math.hypot(max_lon - min_lon, max_lat - min_lat)
    if extent <= 0:
        return None

    def march(sign: int) -> tuple[float, float] | None:
        """March along the major axis in the given direction to find the polygon edge."""
        best: tuple[float, float] | None = None
        steps = 240
        for index in range(steps + 1):
            dist = extent * index / steps
            lon = center_lon + sign * ux * dist
            lat = center_lat + sign * uy * dist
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
    """Return the major-axis unit vector and projection span for a polygon ring."""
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


def polylabel_point(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Approximate the pole of inaccessibility for a polygon ring."""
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
            cx = x_coord + half
            cy = y_coord + half
            dist = point_to_polygon_signed_distance(cx, cy, points)
            cells.append((cx, cy, half, dist))
            y_coord += size
        x_coord += size

    center = bounds_center(points)
    best_x, best_y = center
    best_dist = point_to_polygon_signed_distance(best_x, best_y, points)
    for cx, cy, _, dist in cells:
        if dist > best_dist:
            best_x, best_y, best_dist = cx, cy, dist

    precision = size / 200.0
    while cells:
        best_index = max(
            range(len(cells)),
            key=lambda index: cells[index][3] + cells[index][2] * math.sqrt(2),
        )
        cx, cy, half, dist = cells.pop(best_index)

        if dist > best_dist:
            best_x, best_y, best_dist = cx, cy, dist

        if (dist + half * math.sqrt(2)) - best_dist <= precision:
            continue

        next_half = half / 2.0
        for dx in (-next_half, next_half):
            for dy in (-next_half, next_half):
                nx = cx + dx
                ny = cy + dy
                next_dist = point_to_polygon_signed_distance(nx, ny, points)
                cells.append((nx, ny, next_half, next_dist))

    if best_dist <= 0:
        return None
    return best_x, best_y


def nearest_inside_to_target(
    points: list[tuple[float, float]],
    target_lon: float,
    target_lat: float,
) -> tuple[float, float]:
    """Clamp a target point to the nearest sampled point that stays inside the polygon."""
    if point_in_polygon(target_lon, target_lat, points):
        return target_lon, target_lat

    min_lon, max_lon, min_lat, max_lat = polygon_bounds(points)
    best: tuple[float, float] | None = None
    best_dist = math.inf
    steps = 60
    for lon_index in range(steps + 1):
        lon = min_lon + (max_lon - min_lon) * lon_index / steps
        for lat_index in range(steps + 1):
            lat = min_lat + (max_lat - min_lat) * lat_index / steps
            if not point_in_polygon(lon, lat, points):
                continue
            dist = (lon - target_lon) ** 2 + (lat - target_lat) ** 2
            if dist < best_dist:
                best_dist = dist
                best = (lon, lat)

    if best is not None:
        return best
    return points[0]


def best_interior_point(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Choose a stable interior anchor point for a block label placemark."""
    polylabel = polylabel_point(points)
    if polylabel is not None:
        return polylabel

    centroid = polygon_centroid(points)
    if centroid is not None and point_in_polygon(centroid[0], centroid[1], points):
        return centroid

    center = bounds_center(points)
    if point_in_polygon(center[0], center[1], points):
        return center

    min_lon = min(lon for lon, _ in points)
    max_lon = max(lon for lon, _ in points)
    min_lat = min(lat for _, lat in points)
    max_lat = max(lat for _, lat in points)

    best: tuple[float, float] | None = None
    best_dist = math.inf
    steps = 40
    for lon_index in range(steps + 1):
        lon = min_lon + (max_lon - min_lon) * lon_index / steps
        for lat_index in range(steps + 1):
            lat = min_lat + (max_lat - min_lat) * lat_index / steps
            if not point_in_polygon(lon, lat, points):
                continue
            dist = (lon - center[0]) ** 2 + (lat - center[1]) ** 2
            if dist < best_dist:
                best_dist = dist
                best = (lon, lat)

    if best is not None:
        return best

    for lon, lat in points:
        if point_in_polygon(lon, lat, points):
            return (lon, lat)

    return points[0]
