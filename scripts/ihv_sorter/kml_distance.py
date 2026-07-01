"""Distance and nearest-block helpers for sorter KML geometry."""

from __future__ import annotations

import math

_EARTH_RADIUS_M = 6_371_000.0


def haversine_dist_m(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
) -> float:
    """Compute the great-circle distance in metres between two WGS-84 points.

    Args:
        lon1: Longitude of the first point in decimal degrees.
        lat1: Latitude of the first point in decimal degrees.
        lon2: Longitude of the second point in decimal degrees.
        lat2: Latitude of the second point in decimal degrees.

    Returns:
        Distance in metres.
    """

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    )
    return _EARTH_RADIUS_M * 2 * math.asin(math.sqrt(a))


def nearest_block_for_point(
    lon: float,
    lat: float,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> tuple[str, float] | None:
    """Return the name and distance of the closest block polygon.

    Iterates every vertex of every polygon in every block and returns the block whose nearest
    vertex is closest to ``(lon, lat)``.

    Args:
        lon: Query longitude in decimal degrees.
        lat: Query latitude in decimal degrees.
        block_polygons: Block polygons keyed by block name.

    Returns:
        ``(block_name, distance_m)`` or ``None`` when no polygons are available.
    """

    best_block: str | None = None
    best_dist = math.inf
    for block_id, polygons in block_polygons.items():
        for polygon in polygons:
            for vlon, vlat in polygon:
                distance_m = haversine_dist_m(lon, lat, vlon, vlat)
                if distance_m < best_dist:
                    best_dist = distance_m
                    best_block = block_id
    if best_block is None:
        return None
    return best_block, best_dist


def nearest_block_across_points(
    points: list[tuple[float, float]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> tuple[str, float] | None:
    """Return the nearest block and distance for a collection of GPS points.

    Selects the ``(block, distance)`` pair with the minimum distance across all points.

    Args:
        points: Longitude/latitude points to query.
        block_polygons: Block polygons keyed by block name.

    Returns:
        ``(block_name, distance_m)`` or ``None`` when no data is available.
    """

    best: tuple[str, float] | None = None
    for lon, lat in points:
        result = nearest_block_for_point(lon, lat, block_polygons)
        if result is None:
            continue
        if best is None or result[1] < best[1]:
            best = result
    return best


__all__ = [
    "haversine_dist_m",
    "nearest_block_across_points",
    "nearest_block_for_point",
]
