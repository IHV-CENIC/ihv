"""Shared ElementTree helpers for KML documents."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterator

from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points
from GIS.scripts.text_normalization import normalize_text


KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"
CONTAINER_TAGS = {f"{KML}Document", f"{KML}Folder"}


def visible_name(node: ET.Element) -> str:
    """Return the normalized visible name for one KML node."""
    name_el = node.find("kml:name", KML_NS)
    return normalize_text(name_el.text if name_el is not None else "")


def require_document(root: ET.Element) -> ET.Element:
    """Return the top-level KML Document element or raise a consistent parse error."""
    document = root.find("kml:Document", KML_NS)
    if document is None:
        raise ValueError("doc.kml has no Document element")
    return document


def document_or_folder_container(root: ET.Element) -> ET.Element:
    """Return the root KML Document, falling back to a root Folder container."""
    container = root.find("kml:Document", KML_NS)
    if container is None:
        container = root.find("kml:Folder", KML_NS)
    if container is None:
        raise ValueError("doc.kml has no Document or Folder container")
    return container


def style_url_id(value: str | None) -> str | None:
    """Return a local style ID from one KML style URL."""
    text = normalize_text(value)
    if not text.startswith("#"):
        return None
    return text[1:]


def iter_kml_children(parent: ET.Element, tag_name: str) -> Iterator[ET.Element]:
    """Yield direct KML children with the requested local tag name."""
    yield from parent.findall(f"kml:{tag_name}", KML_NS)


def iter_kml_descendants(root: ET.Element, tag_name: str) -> Iterator[ET.Element]:
    """Yield descendant KML elements with the requested local tag name."""
    yield from root.findall(f".//kml:{tag_name}", KML_NS)


def iter_placemarks(root: ET.Element) -> Iterator[ET.Element]:
    """Yield descendant placemarks below one KML element."""
    yield from iter_kml_descendants(root, "Placemark")


def coordinate_rings_from_element(element: ET.Element) -> list[list[tuple[float, float]]]:
    """Extract polygon-sized coordinate rings from a KML element subtree.

    Args:
        element: KML element whose descendants may contain ``coordinates`` nodes.

    Returns:
        Parsed ``(lon, lat)`` coordinate rings with at least three points. Malformed
        coordinate tokens are skipped by the shared coordinate parser.
    """
    rings: list[list[tuple[float, float]]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = parse_kml_coordinate_points(child.text or "")
        if len(points) >= 3:
            rings.append(points)
    return rings


def find_kml_child_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> ET.Element | None:
    """Return the first direct KML child with the requested visible name."""
    for child in iter_kml_children(parent, tag_name):
        if visible_name(child) == name:
            return child
    return None


def remove_kml_children_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> int:
    """Remove direct KML children with the requested visible name."""
    removed = 0
    for child in list(parent):
        if child.tag != f"{KML}{tag_name}":
            continue
        if visible_name(child) == name:
            parent.remove(child)
            removed += 1
    return removed


def remove_kml_descendants_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> int:
    """Remove descendant KML elements with the requested visible name."""
    removed = 0
    for child in list(parent):
        if child.tag == f"{KML}{tag_name}" and visible_name(child) == name:
            parent.remove(child)
            removed += 1
            continue
        removed += remove_kml_descendants_by_name(child, tag_name, name)
    return removed


def has_kml_child(parent: ET.Element, tag_name: str) -> bool:
    """Return whether one direct KML child with the requested local tag exists."""
    return next(iter_kml_children(parent, tag_name), None) is not None


def has_kml_descendant(root: ET.Element, tag_name: str) -> bool:
    """Return whether one descendant KML element with the requested local tag exists."""
    return next(iter_kml_descendants(root, tag_name), None) is not None


def has_point_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has direct KML Point geometry."""
    return has_kml_child(placemark, "Point")


def has_multi_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has direct KML MultiGeometry content."""
    return has_kml_child(placemark, "MultiGeometry")


def has_polygon_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has descendant KML Polygon geometry."""
    return has_kml_descendant(placemark, "Polygon")


def child_text(parent: ET.Element, tag_name: str, default: str = "") -> str:
    """Return one direct KML child element's text."""
    return parent.findtext(f"kml:{tag_name}", default=default, namespaces=KML_NS)


def placemark_style_url(placemark: ET.Element) -> str:
    """Return the normalized style URL referenced by one placemark."""
    return normalize_text(child_text(placemark, "styleUrl"))


def placemark_style_id(placemark: ET.Element) -> str | None:
    """Return the style ID referenced by one placemark."""
    return style_url_id(placemark_style_url(placemark))


def set_placemark_style_id(placemark: ET.Element, style_id: str) -> None:
    """Point one placemark at a style selector by ID."""
    set_child_text(placemark, "styleUrl", f"#{style_id}")


def set_placemark_name(placemark: ET.Element, name: str) -> None:
    """Set or create one placemark name."""
    set_child_text(placemark, "name", name)


def ensure_kml_child(parent: ET.Element, tag_name: str) -> ET.Element:
    """Return one direct KML child element, creating it when missing."""
    element = parent.find(f"kml:{tag_name}", KML_NS)
    if element is None:
        element = ET.SubElement(parent, f"{KML}{tag_name}")
    return element


def set_child_text(parent: ET.Element, tag_name: str, text: str) -> ET.Element:
    """Set or create one direct KML child element's text."""
    element = ensure_kml_child(parent, tag_name)
    element.text = text
    return element


def referenced_archive_paths(root: ET.Element) -> set[str]:
    """Return relative KMZ archive paths still referenced by the KML tree."""
    paths: set[str] = set()
    for href in root.findall(".//kml:href", KML_NS):
        value = normalize_text(href.text)
        if not value or "://" in value or value.startswith("#"):
            continue
        paths.add(value)
    return paths


__all__ = [
    "CONTAINER_TAGS",
    "KML",
    "KML_NS",
    "KML_NS_URI",
    "child_text",
    "coordinate_rings_from_element",
    "document_or_folder_container",
    "ensure_kml_child",
    "find_kml_child_by_name",
    "has_kml_child",
    "has_kml_descendant",
    "has_multi_geometry",
    "has_point_geometry",
    "has_polygon_geometry",
    "iter_kml_children",
    "iter_kml_descendants",
    "iter_placemarks",
    "placemark_style_url",
    "placemark_style_id",
    "referenced_archive_paths",
    "remove_kml_children_by_name",
    "remove_kml_descendants_by_name",
    "require_document",
    "set_child_text",
    "set_placemark_name",
    "set_placemark_style_id",
    "style_url_id",
    "visible_name",
]
