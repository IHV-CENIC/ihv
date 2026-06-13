"""Shared ElementTree helpers for KML documents."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from copy import deepcopy

from GIS.scripts.text_normalization import normalize_text


KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"
STYLE_SELECTOR_TAGS = {f"{KML}Style", f"{KML}StyleMap"}
CONTAINER_TAGS = {f"{KML}Document", f"{KML}Folder"}
ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_]+")


def visible_name(node: ET.Element) -> str:
    """Return the normalized visible name for one KML node."""
    name_el = node.find("kml:name", KML_NS)
    return normalize_text(name_el.text if name_el is not None else "")


def sanitize_identifier(value: str) -> str:
    """Return a safe style ID fragment."""
    sanitized = ID_SANITIZE_RE.sub("_", value.strip("#"))
    sanitized = sanitized.strip("_")
    return sanitized or "style"


def style_url_id(value: str | None) -> str | None:
    """Return a local style ID from one KML style URL."""
    text = normalize_text(value)
    if not text.startswith("#"):
        return None
    return text[1:]


def placemark_style_id(placemark: ET.Element) -> str | None:
    """Return the style ID referenced by one placemark."""
    return style_url_id(
        placemark.findtext("kml:styleUrl", default="", namespaces=KML_NS)
    )


def set_placemark_style_id(placemark: ET.Element, style_id: str) -> None:
    """Point one placemark at a style selector by ID."""
    style_url = placemark.find("kml:styleUrl", KML_NS)
    if style_url is None:
        style_url = ET.SubElement(placemark, f"{KML}styleUrl")
    style_url.text = f"#{style_id}"


def set_placemark_name(placemark: ET.Element, name: str) -> None:
    """Set or create one placemark name."""
    name_el = placemark.find("kml:name", KML_NS)
    if name_el is None:
        name_el = ET.SubElement(placemark, f"{KML}name")
    name_el.text = name


def label_style_scale(style: ET.Element) -> float:
    """Return a Style selector's LabelStyle scale, defaulting to KML's scale of 1."""
    scale_text = style.findtext("kml:LabelStyle/kml:scale", namespaces=KML_NS)
    if not scale_text:
        return 1.0
    try:
        return float(scale_text)
    except ValueError:
        return 1.0


def set_label_style_scale(style: ET.Element, scale: float) -> None:
    """Set or create a Style selector's LabelStyle scale."""
    label_style = style.find("kml:LabelStyle", KML_NS)
    if label_style is None:
        label_style = ET.SubElement(style, f"{KML}LabelStyle")
    scale_el = label_style.find("kml:scale", KML_NS)
    if scale_el is None:
        scale_el = ET.SubElement(label_style, f"{KML}scale")
    scale_el.text = f"{scale:g}"


def unique_style_id(root: ET.Element, prefix: str, source_id: str) -> str:
    """Build a style ID that does not collide with an existing selector."""
    existing_ids = {
        node.attrib["id"]
        for node in root.iter()
        if node.tag in STYLE_SELECTOR_TAGS and "id" in node.attrib
    }
    base_id = f"{prefix}_{sanitize_identifier(source_id)}"
    candidate = base_id
    index = 2
    while candidate in existing_ids:
        candidate = f"{base_id}_{index}"
        index += 1
    return candidate


def find_style_selector(
    root: ET.Element,
    style_id: str,
) -> tuple[ET.Element, ET.Element] | None:
    """Return one style selector and its parent by ID."""
    for parent in root.iter():
        for child in list(parent):
            if child.tag not in STYLE_SELECTOR_TAGS:
                continue
            if child.attrib.get("id") == style_id:
                return child, parent
    return None


def clone_style_selector_node(
    *,
    source_root: ET.Element,
    source_id: str,
    clone_id: str,
    target_parent: ET.Element | None = None,
    map_dependency: Callable[[str], str] | None = None,
    transform: Callable[[ET.Element], None] | None = None,
) -> ET.Element | None:
    """Clone one style selector and optionally remap StyleMap dependencies."""
    selector_with_parent = find_style_selector(source_root, source_id)
    if selector_with_parent is None:
        return None

    selector, source_parent = selector_with_parent
    cloned = deepcopy(selector)
    cloned.attrib["id"] = clone_id

    if map_dependency is not None and cloned.tag == f"{KML}StyleMap":
        for style_url in cloned.findall(".//kml:styleUrl", KML_NS):
            dependency_id = style_url_id(style_url.text)
            if dependency_id is None:
                continue
            style_url.text = f"#{map_dependency(dependency_id)}"

    if transform is not None:
        transform(cloned)

    append_parent = target_parent if target_parent is not None else source_parent
    append_parent.append(cloned)
    return cloned


def collect_placemark_style_ids(root: ET.Element) -> set[str]:
    """Collect style IDs referenced directly by retained placemarks."""
    style_ids: set[str] = set()
    for placemark in root.findall(".//kml:Placemark", KML_NS):
        style_id = placemark_style_id(placemark)
        if style_id is not None:
            style_ids.add(style_id)
    return style_ids


def collect_style_dependencies(root: ET.Element, style_ids: set[str]) -> set[str]:
    """Expand style IDs through retained StyleMap dependencies."""
    required = set(style_ids)
    changed = True
    while changed:
        changed = False
        for selector in root.iter():
            if selector.tag not in STYLE_SELECTOR_TAGS:
                continue
            if selector.attrib.get("id") not in required:
                continue
            for style_url in selector.findall(".//kml:styleUrl", KML_NS):
                style_id = style_url_id(style_url.text)
                if style_id is not None and style_id not in required:
                    required.add(style_id)
                    changed = True
    return required


def prune_unused_styles(node: ET.Element, required_style_ids: set[str]) -> int:
    """Remove unused style selectors from a pruned KML tree."""
    removed = 0
    for child in list(node):
        if child.tag in STYLE_SELECTOR_TAGS:
            style_id = child.attrib.get("id")
            if style_id and style_id not in required_style_ids:
                node.remove(child)
                removed += 1
            continue
        if child.tag in CONTAINER_TAGS:
            removed += prune_unused_styles(child, required_style_ids)
    return removed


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
    "STYLE_SELECTOR_TAGS",
    "clone_style_selector_node",
    "collect_placemark_style_ids",
    "collect_style_dependencies",
    "find_style_selector",
    "label_style_scale",
    "placemark_style_id",
    "prune_unused_styles",
    "referenced_archive_paths",
    "sanitize_identifier",
    "set_label_style_scale",
    "set_placemark_name",
    "set_placemark_style_id",
    "style_url_id",
    "unique_style_id",
    "visible_name",
]
