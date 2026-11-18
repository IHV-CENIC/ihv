"""Distance and nearest-block helpers for sorter KML geometry."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math

from common.values.geographic_distance import haversine_distance as _haversine_distance


def nearest_block_for_point(
    lon: float,
    lat: float,
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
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
                distance_m = _haversine_distance(
                    lat,
                    lon,
                    vlat,
                    vlon,
                    unit="m",
                )
                if distance_m < best_dist:
                    best_dist = distance_m
                    best_block = block_id
    if best_block is None:
        return None
    return best_block, best_dist


def nearest_block_across_points(
    points: Sequence[tuple[float, float]],
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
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
    "nearest_block_across_points",
    "nearest_block_for_point",
]
