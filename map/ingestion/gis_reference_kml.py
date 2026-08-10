"""Normalize KML hierarchy, features, and metadata from a GIS reference snapshot.

The archive owner supplies the retained KML payload and archive identity. This module converts
that payload into queryable feature, container, style, and schema records without knowing how
the surrounding KMZ is stored or persisted.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Any
import xml.etree.ElementTree as ET


_CONTAINER_TAGS = {"Document", "Folder"}
_GEOMETRY_TAGS = {"Point", "LineString", "Polygon", "MultiGeometry"}
_RESOURCE_REFERENCE = re.compile(r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", re.I)


@dataclass(frozen=True)
class GisReferenceKml:
    """Normalized records extracted from one retained KML payload.

    Attributes:
        document_name: Direct name of the root KML document, when present.
        features: Placemark records in source traversal order.
        containers: Document and Folder metadata in source traversal order.
        styles: Serialized Style and StyleMap definitions.
        schemas: Serialized KML Schema definitions.
        geometry_counts: Feature counts keyed by normalized geometry kind.
    """

    document_name: str | None
    features: tuple[dict[str, Any], ...]
    containers: list[dict[str, Any]]
    styles: list[dict[str, Any]]
    schemas: list[dict[str, Any]]
    geometry_counts: dict[str, int]


def parse_gis_reference_kml(payload: bytes, *, archive_id: str) -> GisReferenceKml:
    """Parse a retained KML payload into queryable GIS reference records.

    Args:
        payload: Complete KML document bytes from the source archive.
        archive_id: Stable identity copied into every feature record.

    Returns:
        Normalized document metadata, features, containers, styles, schemas, and geometry
        counts.

    Raises:
        ET.ParseError: If the payload is not well-formed XML.
        ValueError: If a KML coordinate contains a nonnumeric value.
    """
    root = ET.fromstring(payload)
    features, containers = _feature_records(root, archive_id)
    return GisReferenceKml(
        document_name=_direct_text(_document(root), "name"),
        features=features,
        containers=containers,
        styles=_serialized_elements(root, {"Style", "StyleMap"}),
        schemas=_serialized_elements(root, {"Schema"}),
        geometry_counts=_geometry_counts(features),
    )


def normalize_kmz_resource_path(value: str) -> str:
    """Return the stable POSIX path used to join KML references to KMZ entries.

    Args:
        value: Relative KML resource reference or ZIP entry name.

    Returns:
        A POSIX path without a leading ``./`` segment.
    """
    return str(PurePosixPath(value.removeprefix("./")))


def _feature_records(
    root: ET.Element,
    archive_id: str,
) -> tuple[tuple[dict[str, Any], ...], list[dict[str, Any]]]:
    """Walk KML containers and return ordered feature and container records.

    Args:
        root: Parsed KML root element.
        archive_id: Stable identity copied into feature records.

    Returns:
        A tuple containing immutable feature traversal results and mutable JSON-ready
        container records.
    """
    features: list[dict[str, Any]] = []
    containers: list[dict[str, Any]] = []

    def walk(element: ET.Element, path: tuple[str, ...]) -> None:
        """Append records beneath one KML element while retaining its named path."""
        for child in element:
            tag = _local_name(child.tag)
            if tag == "Placemark":
                features.append(_feature_record(child, archive_id, path, len(features) + 1))
            elif tag in _CONTAINER_TAGS:
                name = _direct_text(child, "name") or f"{tag} {len(containers) + 1}"
                child_path = (*path, name)
                containers.append(_container_record(child, tag, child_path))
                walk(child, child_path)

    walk(root, ())
    return tuple(features), containers


def _feature_record(
    placemark: ET.Element,
    archive_id: str,
    container_path: tuple[str, ...],
    position: int,
) -> dict[str, Any]:
    """Normalize one KML Placemark and its retained source XML.

    Args:
        placemark: Placemark element to normalize.
        archive_id: Stable identity copied into the feature record.
        container_path: Named Document and Folder ancestry.
        position: One-based traversal position used when the source has no ID.

    Returns:
        JSON-ready feature metadata and GeoJSON-compatible geometry.
    """
    feature_id = placemark.attrib.get("id") or f"placemark:{position:04d}"
    geometry_element = next(
        (child for child in placemark if _local_name(child.tag) in _GEOMETRY_TAGS),
        None,
    )
    geometry = _geometry(geometry_element) if geometry_element is not None else None
    references = _feature_resource_references(placemark)
    return {
        "archive_id": archive_id,
        "feature_id": feature_id,
        "feature_name": _direct_text(placemark, "name"),
        "feature_kind": geometry["type"] if geometry else "Placemark",
        "container_path": list(container_path),
        "style_url": _direct_text(placemark, "styleUrl"),
        "description": _direct_text(placemark, "description"),
        "geometry": geometry,
        "coordinate_count": _coordinate_count(geometry),
        "resource_references": sorted(references),
        "extended_data": _extended_data(placemark),
        "kml_attributes": dict(placemark.attrib),
        "kml_xml": ET.tostring(placemark, encoding="unicode"),
    }


def _container_record(
    element: ET.Element,
    kind: str,
    path: tuple[str, ...],
) -> dict[str, Any]:
    """Return retained metadata for one KML Document or Folder.

    Args:
        element: Source container element.
        kind: Local KML tag name.
        path: Named ancestry including this container.

    Returns:
        JSON-ready container metadata.
    """
    return {
        "kind": kind,
        "path": list(path),
        "id": element.attrib.get("id"),
        "name": _direct_text(element, "name"),
        "description": _direct_text(element, "description"),
        "style_url": _direct_text(element, "styleUrl"),
        "visibility": _direct_text(element, "visibility"),
        "open": _direct_text(element, "open"),
    }


def _geometry(element: ET.Element) -> dict[str, Any] | None:
    """Convert one supported KML geometry element to GeoJSON-compatible data.

    Args:
        element: Point, LineString, Polygon, or MultiGeometry source element.

    Returns:
        Normalized geometry, or ``None`` when the source has insufficient coordinates.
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
            if _local_name(child.tag) in _GEOMETRY_TAGS
            and (geometry := _geometry(child)) is not None
        ]
        return _multi_geometry(children)
    return None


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


def _coordinate_count(geometry: dict[str, Any] | None) -> int:
    """Count coordinate tuples recursively across one normalized geometry.

    Args:
        geometry: GeoJSON-compatible geometry or ``None``.

    Returns:
        Number of coordinate tuples across simple, multi-, or collection geometry.
    """
    if geometry is None:
        return 0
    if geometry["type"] == "GeometryCollection":
        return sum(_coordinate_count(child) for child in geometry["geometries"])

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


def _extended_data(placemark: ET.Element) -> list[dict[str, Any]]:
    """Retain KML Data and SimpleData values from one Placemark.

    Args:
        placemark: Source feature element.

    Returns:
        JSON-ready data records in source traversal order.
    """
    records: list[dict[str, Any]] = []
    for element in placemark.iter():
        tag = _local_name(element.tag)
        if tag not in {"Data", "SimpleData"}:
            continue
        value = _direct_text(element, "value") if tag == "Data" else (element.text or "")
        records.append(
            {
                "kind": tag,
                "name": element.attrib.get("name"),
                "value": value,
            }
        )
    return records


def _feature_resource_references(placemark: ET.Element) -> set[str]:
    """Return normalized local resource paths referenced by one Placemark.

    Args:
        placemark: Source feature element.

    Returns:
        Local href and HTML description references, excluding external URIs.
    """
    references = {
        (element.text or "").strip()
        for element in placemark.iter()
        if _local_name(element.tag) == "href" and (element.text or "").strip()
    }
    description = _direct_text(placemark, "description") or ""
    references.update(_RESOURCE_REFERENCE.findall(description))
    return {
        normalize_kmz_resource_path(reference)
        for reference in references
        if not _external(reference)
    }


def _serialized_elements(root: ET.Element, tags: set[str]) -> list[dict[str, Any]]:
    """Serialize selected KML definitions with stable identifying metadata.

    Args:
        root: Parsed KML root element.
        tags: Local tag names to retain.

    Returns:
        Element kind, identity, name, and complete XML in source traversal order.
    """
    return [
        {
            "kind": _local_name(element.tag),
            "id": element.attrib.get("id"),
            "name": element.attrib.get("name"),
            "xml": ET.tostring(element, encoding="unicode"),
        }
        for element in root.iter()
        if _local_name(element.tag) in tags
    ]


def _geometry_counts(features: tuple[dict[str, Any], ...]) -> dict[str, int]:
    """Count features by normalized geometry kind in stable key order.

    Args:
        features: Normalized feature records.

    Returns:
        Alphabetically keyed geometry counts.
    """
    counts: dict[str, int] = {}
    for feature in features:
        kind = str(feature["feature_kind"])
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


def _document(root: ET.Element) -> ET.Element:
    """Return the first KML Document, or the root when none exists."""
    return next(
        (element for element in root.iter() if _local_name(element.tag) == "Document"),
        root,
    )


def _direct_text(element: ET.Element, tag: str) -> str | None:
    """Return direct child text for one local KML tag name."""
    child = next((child for child in element if _local_name(child.tag) == tag), None)
    return child.text if child is not None and child.text is not None else None


def _external(value: str) -> bool:
    """Return whether a resource reference uses an external URI scheme."""
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", value, re.I))


def _local_name(tag: str) -> str:
    """Remove an ElementTree namespace prefix from an XML tag."""
    return tag.rsplit("}", 1)[-1]


__all__ = [
    "GisReferenceKml",
    "normalize_kmz_resource_path",
    "parse_gis_reference_kml",
]
