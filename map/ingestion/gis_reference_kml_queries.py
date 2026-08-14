"""Query namespace-independent document metadata from parsed KML trees."""

from __future__ import annotations

import xml.etree.ElementTree as ET


def local_name(tag: str) -> str:
    """Remove an ElementTree namespace prefix from an XML tag.

    Args:
        tag: ElementTree tag with or without a namespace prefix.

    Returns:
        Namespace-independent local tag name.
    """
    return tag.rsplit("}", 1)[-1]


def direct_text(element: ET.Element, tag: str) -> str | None:
    """Return direct child text for one local KML tag name.

    Args:
        element: Parent KML element to query.
        tag: Namespace-independent child tag name.

    Returns:
        Child text when a matching direct child has text, otherwise ``None``.
    """
    child = next((child for child in element if local_name(child.tag) == tag), None)
    return child.text if child is not None and child.text is not None else None


def document(root: ET.Element) -> ET.Element:
    """Return the first KML Document, or the root when none exists.

    Args:
        root: Parsed KML root element.

    Returns:
        First Document in source traversal order, or ``root``.
    """
    return next(
        (element for element in root.iter() if local_name(element.tag) == "Document"),
        root,
    )


def serialized_elements(root: ET.Element, tags: set[str]) -> list[dict[str, str | None]]:
    """Serialize selected KML definitions with stable identifying metadata.

    Args:
        root: Parsed KML root element.
        tags: Namespace-independent tag names to retain.

    Returns:
        Element kind, identity, name, and complete XML in source traversal order.
    """
    return [
        {
            "kind": local_name(element.tag),
            "id": element.attrib.get("id"),
            "name": element.attrib.get("name"),
            "xml": ET.tostring(element, encoding="unicode"),
        }
        for element in root.iter()
        if local_name(element.tag) in tags
    ]


__all__ = ["direct_text", "document", "local_name", "serialized_elements"]
