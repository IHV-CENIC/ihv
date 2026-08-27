"""Decode PostGIS GeoJSON polygon geometry for direct production consumers.

The live boundary reader and explicit KMZ interchange exporter share this owner so coordinate
validation, polygon grouping, hole preservation, and geometry-collection recursion cannot
drift between paths.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, TypeAlias

Coordinate: TypeAlias = tuple[float, float]
PolygonRings: TypeAlias = list[list[Coordinate]]
GeoJsonGeometry: TypeAlias = dict[str, object]


def polygon_groups_from_geojson(
    value: str | Mapping[str, object],
) -> list[PolygonRings]:
    """Decode Polygon, MultiPolygon, or GeometryCollection groups.

    Args:
        value: GeoJSON geometry object or serialized object returned by ``ST_AsGeoJSON``.

    Returns:
        Polygon groups whose first ring is the exterior and remaining rings are holes. Invalid
        coordinate entries and rings with fewer than three usable points are omitted.

    Raises:
        ValueError: If the payload is not an object or uses an unsupported geometry type.
    """
    return _polygon_groups(_parse_geometry(value))


def outer_rings_from_geojson(
    value: str | Mapping[str, object],
) -> list[list[Coordinate]]:
    """Return each usable exterior ring from a PostGIS GeoJSON geometry.

    Args:
        value: GeoJSON geometry object or serialized object returned by ``ST_AsGeoJSON``.

    Returns:
        Exterior rings from every usable polygon group in source order.

    Raises:
        ValueError: If the payload is not an object or uses an unsupported geometry type.
    """
    return [rings[0] for rings in polygon_groups_from_geojson(value) if rings]


def _parse_geometry(value: str | Mapping[str, object]) -> GeoJsonGeometry:
    """Decode and validate one GeoJSON geometry object."""
    parsed: Any = json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, dict):
        raise ValueError("PostGIS returned a non-object GeoJSON geometry")
    return parsed


def _polygon_groups(geometry: GeoJsonGeometry) -> list[PolygonRings]:
    """Recursively normalize polygon groups from one validated geometry object."""
    geometry_type = geometry.get("type")
    if geometry_type == "Polygon":
        return _polygon_groups_from_polygon(geometry.get("coordinates"))
    if geometry_type == "MultiPolygon":
        return _polygon_groups_from_multi_polygon(geometry.get("coordinates"))
    if geometry_type == "GeometryCollection":
        return _polygon_groups_from_collection(geometry.get("geometries"))
    raise ValueError(f"Unsupported PostGIS geometry type: {geometry_type!r}")


def _polygon_groups_from_polygon(coordinates: object) -> list[PolygonRings]:
    """Normalize the rings from one Polygon coordinate payload."""
    if not isinstance(coordinates, list):
        return []
    return [_normalize_polygon(coordinates)]


def _polygon_groups_from_multi_polygon(coordinates: object) -> list[PolygonRings]:
    """Normalize each polygon from one MultiPolygon coordinate payload."""
    if not isinstance(coordinates, list):
        return []
    return [
        _normalize_polygon(polygon) for polygon in coordinates if isinstance(polygon, list)
    ]


def _polygon_groups_from_collection(geometries: object) -> list[PolygonRings]:
    """Flatten supported polygon groups from one GeometryCollection payload."""
    if not isinstance(geometries, list):
        return []
    polygon_groups: list[PolygonRings] = []
    for child in geometries:
        if isinstance(child, dict):
            polygon_groups.extend(_polygon_groups(child))
    return polygon_groups


def _normalize_polygon(rings: list[object]) -> PolygonRings:
    """Convert one GeoJSON polygon coordinate payload to validated coordinate rings."""
    return [points for ring in rings if (points := _normalize_ring(ring))]


def _normalize_ring(ring: object) -> list[Coordinate]:
    """Normalize valid longitude and latitude pairs from one coordinate ring."""
    if not isinstance(ring, list):
        return []
    points: list[Coordinate] = []
    for point in ring:
        if not isinstance(point, list) or len(point) < 2:
            continue
        try:
            points.append((float(point[0]), float(point[1])))
        except (TypeError, ValueError):
            continue
    return points if len(points) >= 3 else []


__all__ = [
    "Coordinate",
    "GeoJsonGeometry",
    "PolygonRings",
    "outer_rings_from_geojson",
    "polygon_groups_from_geojson",
]
