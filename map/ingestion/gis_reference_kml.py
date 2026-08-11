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

from map.ingestion import gis_reference_geometry as _geometry_owner


_CONTAINER_TAGS = {"Document", "Folder"}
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
        (child for child in placemark if _geometry_owner.is_kml_geometry(child)),
        None,
    )
    geometry = (
        _geometry_owner.parse_kml_geometry(geometry_element)
        if geometry_element is not None
        else None
    )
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
        "coordinate_count": _geometry_owner.count_geometry_coordinates(geometry),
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
