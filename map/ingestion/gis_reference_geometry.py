"""Convert retained KML geometry into GeoJSON-compatible records.

The GIS reference document owner supplies geometry elements from placemarks. This module owns
supported KML geometry recognition, recursive conversion, coordinate parsing, and coordinate
counting without knowing about document hierarchy, feature metadata, or KMZ storage.
"""

from __future__ import annotations

from typing import Any
import xml.etree.ElementTree as ET


_GEOMETRY_TAGS = {"Point", "LineString", "Polygon", "MultiGeometry"}


def is_kml_geometry(element: ET.Element) -> bool:
    """Return whether an element is a supported KML geometry.

    Args:
        element: Candidate KML element.

    Returns:
        ``True`` for Point, LineString, Polygon, and MultiGeometry elements.
    """
    return _local_name(element.tag) in _GEOMETRY_TAGS


def parse_kml_geometry(element: ET.Element) -> dict[str, Any] | None:
    """Convert one supported KML geometry element to GeoJSON-compatible data.

    Args:
        element: Point, LineString, Polygon, or MultiGeometry source element.

    Returns:
        Normalized geometry, or ``None`` when the source has insufficient coordinates.

    Raises:
        ValueError: If a retained longitude, latitude, or altitude is not numeric.
    """
    tag = _local_name(element.tag)
    if tag == "Point":
        coordinates = _coordinates(element)
        return {"type": "Point", "coordinates": coordinates[0]} if coordinates else None
    if tag == "LineString":
        coordinates = _coordinates(element)
        return (
            {"type": "LineString", "coordinates": coordinates}
            if len(coordinates) >= 2
            else None
        )
    if tag == "Polygon":
        rings = [
            coordinates
            for ring in element.iter()
            if _local_name(ring.tag) == "LinearRing"
            and len(coordinates := _coordinates(ring)) >= 4
        ]
        return {"type": "Polygon", "coordinates": rings} if rings else None
    if tag == "MultiGeometry":
        children = [
            geometry
            for child in element
            if is_kml_geometry(child) and (geometry := parse_kml_geometry(child)) is not None
        ]
        return _multi_geometry(children)
    return None


def count_geometry_coordinates(geometry: dict[str, Any] | None) -> int:
    """Count coordinate tuples recursively across one normalized geometry.

    Args:
        geometry: GeoJSON-compatible geometry or ``None``.

    Returns:
        Number of coordinate tuples across simple, multi-, or collection geometry.
    """
    if geometry is None:
        return 0
    if geometry["type"] == "GeometryCollection":
        return sum(count_geometry_coordinates(child) for child in geometry["geometries"])

    def count(value: Any) -> int:
        """Count coordinate tuples within nested GeoJSON coordinate arrays."""
        if (
            isinstance(value, list)
            and value
            and all(isinstance(item, (int, float)) for item in value)
        ):
            return 1
        return sum(count(item) for item in value) if isinstance(value, list) else 0

    return count(geometry.get("coordinates"))


def _multi_geometry(children: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Collapse homogeneous KML geometries or retain a mixed collection.

    Args:
        children: Normalized child geometries in source order.

    Returns:
        A multi-geometry, a GeometryCollection, or ``None`` when no child remains.
    """
    if not children:
        return None
    child_types = {child["type"] for child in children}
    homogeneous = {
        "Point": "MultiPoint",
        "LineString": "MultiLineString",
        "Polygon": "MultiPolygon",
    }
    if len(child_types) == 1 and next(iter(child_types)) in homogeneous:
        child_type = next(iter(child_types))
        return {
            "type": homogeneous[child_type],
            "coordinates": [child["coordinates"] for child in children],
        }
    return {"type": "GeometryCollection", "geometries": children}


def _coordinates(element: ET.Element) -> list[list[float]]:
    """Parse longitude, latitude, and altitude tuples beneath a geometry.

    Args:
        element: KML geometry containing an optional coordinates child.

    Returns:
        Three-dimensional coordinate tuples in source order. Missing altitudes become zero.

    Raises:
        ValueError: If a retained longitude, latitude, or altitude is not numeric.
    """
    coordinate_element = next(
        (child for child in element.iter() if _local_name(child.tag) == "coordinates"),
        None,
    )
    if coordinate_element is None or not coordinate_element.text:
        return []
    coordinates: list[list[float]] = []
    for token in coordinate_element.text.split():
        values = token.split(",")
        if len(values) < 2:
            continue
        lon, lat = float(values[0]), float(values[1])
        altitude = float(values[2]) if len(values) > 2 and values[2] else 0.0
        coordinates.append([lon, lat, altitude])
    return coordinates


def _local_name(tag: str) -> str:
    """Remove an ElementTree namespace prefix from an XML tag."""
    return tag.rsplit("}", 1)[-1]


__all__ = [
    "count_geometry_coordinates",
    "is_kml_geometry",
    "parse_kml_geometry",
]
