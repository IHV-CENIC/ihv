"""Mutate names, styles, and child structure in KML element trees."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from GIS.kmz.kml_tree_queries import KML as _KML, visible_name as _visible_name


def remove_kml_children_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> int:
    """Remove direct KML children with the requested visible name.

    Args:
        parent: KML element whose direct children may be removed.
        tag_name: Local KML tag name without a namespace prefix.
        name: Normalized visible name to remove.

    Returns:
        Number of matching direct children removed.
    """

    removed = 0
    for child in list(parent):
        if child.tag != f"{_KML}{tag_name}":
            continue
        if _visible_name(child) == name:
            parent.remove(child)
            removed += 1
    return removed


def remove_kml_descendants_by_name(
    parent: ET.Element,
    tag_name: str,
    name: str,
) -> int:
    """Remove descendant KML elements with the requested visible name.

    Args:
        parent: KML element whose descendants may be removed.
        tag_name: Local KML tag name without a namespace prefix.
        name: Normalized visible name to remove.

    Returns:
        Number of matching descendants removed recursively.
    """

    removed = 0
    for child in list(parent):
        if child.tag == f"{_KML}{tag_name}" and _visible_name(child) == name:
            parent.remove(child)
            removed += 1
            continue
        removed += remove_kml_descendants_by_name(child, tag_name, name)
    return removed


def ensure_kml_child(parent: ET.Element, tag_name: str) -> ET.Element:
    """Return one direct KML child element, creating it when missing.

    Args:
        parent: KML element that should own the child.
        tag_name: Local KML tag name without a namespace prefix.

    Returns:
        The existing or newly created direct child.
    """

    element = parent.find(f"{_KML}{tag_name}")
    if element is None:
        element = ET.SubElement(parent, f"{_KML}{tag_name}")
    return element


def set_child_text(parent: ET.Element, tag_name: str, text: str) -> ET.Element:
    """Set or create one direct KML child element's text.

    Args:
        parent: KML element that should own the child.
        tag_name: Local KML tag name without a namespace prefix.
        text: Text to assign to the child.

    Returns:
        The updated direct child element.
    """

    element = ensure_kml_child(parent, tag_name)
    element.text = text
    return element


def set_placemark_style_id(placemark: ET.Element, style_id: str) -> None:
    """Point one placemark at a style selector by ID.

    Args:
        placemark: KML placemark element to update.
        style_id: Local style identifier without a leading ``#``.

    Returns:
        ``None``. The placemark is updated in place.
    """

    set_child_text(placemark, "styleUrl", f"#{style_id}")


def set_placemark_name(placemark: ET.Element, name: str) -> None:
    """Set or create one placemark name.

    Args:
        placemark: KML placemark element to update.
        name: Visible name text to assign.

    Returns:
        ``None``. The placemark is updated in place.
    """

    set_child_text(placemark, "name", name)


__all__ = [
    "ensure_kml_child",
    "remove_kml_children_by_name",
    "remove_kml_descendants_by_name",
    "set_child_text",
    "set_placemark_name",
    "set_placemark_style_id",
]
