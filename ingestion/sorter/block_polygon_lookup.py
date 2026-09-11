"""Map GPS points to named block polygons.

The sorter receives current typed polygons from PostGIS. Generic polygon containment and
bounds are owned by ``GIS.kmz.kml_polygon_geometry`` because those coordinate algorithms are
storage-format independent.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from GIS.kmz.kml_polygon_geometry import coordinate_bounds, point_in_polygon


def build_block_bounds(
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Pre-compute bounds for each polygon in each block.

    Args:
        block_polygons: Block polygons keyed by block name.

    Returns:
        GeoJSON-ordered ``(min_lon, min_lat, max_lon, max_lat)`` bounds for each polygon,
        grouped by block name.
    """
    return {
        block_id: [coordinate_bounds(polygon) for polygon in polygons]
        for block_id, polygons in block_polygons.items()
    }


def blocks_for_point(
    lon: float,
    lat: float,
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
    block_bounds: Mapping[str, Sequence[tuple[float, float, float, float]]] | None = None,
) -> list[str]:
    """Return every block that contains a point.

    Args:
        lon: Point longitude.
        lat: Point latitude.
        block_polygons: Block polygons keyed by block name.
        block_bounds: Optional pre-computed GeoJSON-ordered polygon bounds.

    Returns:
        Block names that contain the point in deterministic label order.
    """
    hits: list[str] = []
    for block_id, polygons in block_polygons.items():
        bounds_list = block_bounds.get(block_id, []) if block_bounds is not None else []
        for index, polygon in enumerate(polygons):
            if block_bounds is not None and index < len(bounds_list):
                min_lon, min_lat, max_lon, max_lat = bounds_list[index]
                if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
                    continue
            if point_in_polygon(lon, lat, polygon):
                hits.append(block_id)
                break
    return sorted(hits)


__all__ = ["blocks_for_point", "build_block_bounds"]
