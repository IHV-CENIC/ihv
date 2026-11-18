"""Read names, structure, styles, and archive references from KML element trees."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterator

from common.values.text_values import collapsed_text as _collapsed_text


KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"
CONTAINER_TAGS = {f"{KML}Document", f"{KML}Folder"}


def visible_name(node: ET.Element) -> str:
    """Return the normalized visible name for one KML node.

    Args:
        node: KML element that may contain a direct ``name`` child.

    Returns:
        Normalized name text, or an empty string when no usable name exists.
    """

    name_el = node.find("kml:name", KML_NS)
    return _collapsed_text(name_el.text if name_el is not None else "")


def require_document(root: ET.Element) -> ET.Element:
    """Return the top-level KML Document element.

    Args:
        root: Parsed KML root element.

    Returns:
        The root's direct ``Document`` child.

    Raises:
        ValueError: If the root has no KML ``Document`` child.
    """

    document = root.find("kml:Document", KML_NS)
    if document is None:
        raise ValueError("doc.kml has no Document element")
    return document


def document_or_folder_container(root: ET.Element) -> ET.Element:
    """Return the root KML Document or Folder container.

    Args:
        root: Parsed KML root element.

    Returns:
        The root's direct ``Document`` child, or its direct ``Folder`` child.

    Raises:
        ValueError: If neither supported container exists.
    """

    container = root.find("kml:Document", KML_NS)
    if container is None:
        container = root.find("kml:Folder", KML_NS)
    if container is None:
        raise ValueError("doc.kml has no Document or Folder container")
    return container


def style_url_id(value: str | None) -> str | None:
    """Return a local style ID from one KML style URL.

    Args:
        value: Raw style URL text.

    Returns:
        The identifier after ``#`` for a local style reference, otherwise ``None``.
    """

    text = _collapsed_text(value)
    if not text.startswith("#"):
        return None
    return text[1:]


def iter_kml_children(parent: ET.Element, tag_name: str) -> Iterator[ET.Element]:
    """Yield direct KML children with the requested local tag name.

    Args:
        parent: KML element whose direct children should be inspected.
        tag_name: Local KML tag name without a namespace prefix.

    Yields:
        Matching direct children in document order.
    """

    yield from parent.findall(f"kml:{tag_name}", KML_NS)


def iter_kml_descendants(root: ET.Element, tag_name: str) -> Iterator[ET.Element]:
    """Yield descendant KML elements with the requested local tag name.

    Args:
        root: KML element whose descendants should be inspected.
        tag_name: Local KML tag name without a namespace prefix.

    Yields:
        Matching descendants in document order.
    """

    yield from root.findall(f".//kml:{tag_name}", KML_NS)


def iter_placemarks(root: ET.Element) -> Iterator[ET.Element]:
    """Yield descendant placemarks below one KML element.

    Args:
        root: KML element whose descendants should be inspected.

    Yields:
        Descendant KML ``Placemark`` elements in document order.
    """

    yield from iter_kml_descendants(root, "Placemark")


def find_kml_child_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> ET.Element | None:
    """Return the first direct KML child with the requested visible name.

    Args:
        parent: KML element whose direct children should be searched.
        tag_name: Local KML tag name without a namespace prefix.
        name: Normalized visible name to match.

    Returns:
        The first matching child, or ``None`` when no child matches.
    """

    for child in iter_kml_children(parent, tag_name):
        if visible_name(child) == name:
            return child
    return None


def has_kml_child(parent: ET.Element, tag_name: str) -> bool:
    """Return whether one direct KML child with the requested local tag exists.

    Args:
        parent: KML element whose direct children should be inspected.
        tag_name: Local KML tag name without a namespace prefix.

    Returns:
        ``True`` when a matching direct child exists.
    """

    return next(iter_kml_children(parent, tag_name), None) is not None


def has_kml_descendant(root: ET.Element, tag_name: str) -> bool:
    """Return whether one descendant KML element with the requested local tag exists.

    Args:
        root: KML element whose descendants should be inspected.
        tag_name: Local KML tag name without a namespace prefix.

    Returns:
        ``True`` when a matching descendant exists.
    """

    return next(iter_kml_descendants(root, tag_name), None) is not None


def has_point_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has direct KML Point geometry.

    Args:
        placemark: KML placemark element to inspect.

    Returns:
        ``True`` when the placemark has a direct ``Point`` child.
    """

    return has_kml_child(placemark, "Point")


def has_multi_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has direct KML MultiGeometry content.

    Args:
        placemark: KML placemark element to inspect.

    Returns:
        ``True`` when the placemark has a direct ``MultiGeometry`` child.
    """

    return has_kml_child(placemark, "MultiGeometry")


def has_polygon_geometry(placemark: ET.Element) -> bool:
    """Return whether one placemark has descendant KML Polygon geometry.

    Args:
        placemark: KML placemark element to inspect.

    Returns:
        ``True`` when the placemark has a descendant ``Polygon`` element.
    """

    return has_kml_descendant(placemark, "Polygon")


def child_text(parent: ET.Element, tag_name: str, default: str = "") -> str:
    """Return one direct KML child element's text.

    Args:
        parent: KML element whose direct child should be read.
        tag_name: Local KML tag name without a namespace prefix.
        default: Text returned when the child is absent.

    Returns:
        Child text, or ``default`` when the child is absent.
    """

    return parent.findtext(f"kml:{tag_name}", default=default, namespaces=KML_NS)


def placemark_style_url(placemark: ET.Element) -> str:
    """Return the normalized style URL referenced by one placemark.

    Args:
        placemark: KML placemark element to inspect.

    Returns:
        Normalized direct ``styleUrl`` text.
    """

    return _collapsed_text(child_text(placemark, "styleUrl"))


def placemark_style_id(placemark: ET.Element) -> str | None:
    """Return the style ID referenced by one placemark.

    Args:
        placemark: KML placemark element to inspect.

    Returns:
        Referenced local style ID, or ``None`` for a non-local or missing URL.
    """

    return style_url_id(placemark_style_url(placemark))


def referenced_archive_paths(root: ET.Element) -> set[str]:
    """Return relative KMZ archive paths still referenced by the KML tree.

    Args:
        root: KML element whose descendant ``href`` values should be collected.

    Returns:
        Relative non-fragment archive paths referenced by descendant elements.
    """

    paths: set[str] = set()
    for href in root.findall(".//kml:href", KML_NS):
        value = _collapsed_text(href.text)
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
    "document_or_folder_container",
    "find_kml_child_by_name",
    "has_kml_child",
    "has_kml_descendant",
    "has_multi_geometry",
    "has_point_geometry",
    "has_polygon_geometry",
    "iter_kml_children",
    "iter_kml_descendants",
    "iter_placemarks",
    "placemark_style_id",
    "placemark_style_url",
    "referenced_archive_paths",
    "require_document",
    "style_url_id",
    "visible_name",
]
