"""Project KML feature, container, and embedded-resource records."""

from __future__ import annotations

from pathlib import PurePosixPath
import re
from typing import Any
import xml.etree.ElementTree as ET

from GIS.scripts.xml_namespaces import local_name as _local_name
from map.ingestion import gis_reference_geometry as _geometry_owner
from map.ingestion import gis_reference_kml_queries as _query_owner


_CONTAINER_TAGS = {"Document", "Folder"}
_RESOURCE_REFERENCE = re.compile(r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", re.I)


def normalize_kmz_resource_path(value: str) -> str:
    """Return the stable POSIX path used to join KML references to KMZ entries.

    Args:
        value: Relative KML resource reference or ZIP entry name.

    Returns:
        A POSIX path without a leading ``./`` segment.
    """
    return str(PurePosixPath(value.removeprefix("./")))


def feature_records(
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
                name = (
                    _query_owner.direct_text(child, "name") or f"{tag} {len(containers) + 1}"
                )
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
    """Normalize one KML Placemark and its retained source XML."""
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
        "feature_name": _query_owner.direct_text(placemark, "name"),
        "feature_kind": geometry["type"] if geometry else "Placemark",
        "container_path": list(container_path),
        "style_url": _query_owner.direct_text(placemark, "styleUrl"),
        "description": _query_owner.direct_text(placemark, "description"),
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
    """Return retained metadata for one KML Document or Folder."""
    return {
        "kind": kind,
        "path": list(path),
        "id": element.attrib.get("id"),
        "name": _query_owner.direct_text(element, "name"),
        "description": _query_owner.direct_text(element, "description"),
        "style_url": _query_owner.direct_text(element, "styleUrl"),
        "visibility": _query_owner.direct_text(element, "visibility"),
        "open": _query_owner.direct_text(element, "open"),
    }


def _extended_data(placemark: ET.Element) -> list[dict[str, Any]]:
    """Retain KML Data and SimpleData values from one Placemark."""
    records: list[dict[str, Any]] = []
    for element in placemark.iter():
        tag = _local_name(element.tag)
        if tag not in {"Data", "SimpleData"}:
            continue
        value = (
            _query_owner.direct_text(element, "value")
            if tag == "Data"
            else (element.text or "")
        )
        records.append({"kind": tag, "name": element.attrib.get("name"), "value": value})
    return records


def _feature_resource_references(placemark: ET.Element) -> set[str]:
    """Return normalized local resource paths referenced by one Placemark."""
    references = {
        (element.text or "").strip()
        for element in placemark.iter()
        if _local_name(element.tag) == "href" and (element.text or "").strip()
    }
    description = _query_owner.direct_text(placemark, "description") or ""
    references.update(_RESOURCE_REFERENCE.findall(description))
    return {
        normalize_kmz_resource_path(reference)
        for reference in references
        if not _external(reference)
    }


def _external(value: str) -> bool:
    """Return whether a resource reference uses an external URI scheme."""
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", value, re.I))


__all__ = ["feature_records", "normalize_kmz_resource_path"]
