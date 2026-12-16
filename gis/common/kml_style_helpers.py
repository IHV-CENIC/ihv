"""KML Style and StyleMap helper functions."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator, MutableMapping
from copy import deepcopy

from gis.common.kml_tree_mutations import ensure_kml_child, set_child_text
from common.gis.kml_tree_queries import (
    CONTAINER_TAGS,
    KML,
    child_text,
    iter_kml_children,
    iter_kml_descendants,
    iter_placemarks,
    placemark_style_id,
    style_url_id,
)
from common.values.text_values import collapsed_text as _collapsed_text

STYLE_SELECTOR_TAGS = {f"{KML}Style", f"{KML}StyleMap"}
ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_]+")


def sanitize_identifier(value: str) -> str:
    """Return a safe style ID fragment."""
    sanitized = ID_SANITIZE_RE.sub("_", value.strip("#"))
    sanitized = sanitized.strip("_")
    return sanitized or "style"


def is_style_selector(node: ET.Element) -> bool:
    """Return whether one node is a KML style selector."""
    return node.tag in STYLE_SELECTOR_TAGS


def iter_style_selectors(root: ET.Element) -> Iterator[ET.Element]:
    """Yield all style selectors below one KML root, including the root itself."""
    for node in root.iter():
        if is_style_selector(node):
            yield node


def iter_style_selectors_with_parent(
    root: ET.Element,
) -> Iterator[tuple[ET.Element, ET.Element]]:
    """Yield style selectors with their direct parent elements."""
    for parent in root.iter():
        for child in list(parent):
            if is_style_selector(child):
                yield child, parent


def label_style_scale(style: ET.Element) -> float:
    """Return a Style selector's LabelStyle scale, defaulting to KML's scale of 1."""
    label_style = next(iter_kml_children(style, "LabelStyle"), None)
    scale_text = child_text(label_style, "scale") if label_style is not None else ""
    if not scale_text:
        return 1.0
    try:
        return float(scale_text)
    except ValueError:
        return 1.0


def set_label_style_scale(style: ET.Element, scale: float) -> None:
    """Set or create a Style selector's LabelStyle scale."""
    label_style = ensure_kml_child(style, "LabelStyle")
    set_child_text(label_style, "scale", f"{scale:g}")


def unique_style_id(root: ET.Element, prefix: str, source_id: str) -> str:
    """Build a style ID that does not collide with an existing selector."""
    existing_ids = {
        selector.attrib["id"]
        for selector in iter_style_selectors(root)
        if "id" in selector.attrib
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
    for selector, parent in iter_style_selectors_with_parent(root):
        if selector.attrib.get("id") == style_id:
            return selector, parent
    return None


def resolve_style_selector(
    root: ET.Element,
    style_ref: str,
    *,
    style_map_key: str = "normal",
) -> ET.Element | None:
    """Resolve a style URL or ID to its Style selector, following one StyleMap key."""
    selector_id = style_url_id(style_ref) or _collapsed_text(style_ref).lstrip("#")
    if not selector_id:
        return None

    selector_with_parent = find_style_selector(root, selector_id)
    if selector_with_parent is None:
        return None

    selector, _parent = selector_with_parent
    if selector.tag == f"{KML}Style":
        return selector
    if selector.tag != f"{KML}StyleMap":
        return None

    for pair in iter_kml_children(selector, "Pair"):
        if child_text(pair, "key") != style_map_key:
            continue
        nested_ref = child_text(pair, "styleUrl")
        if nested_ref:
            return resolve_style_selector(root, nested_ref, style_map_key=style_map_key)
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
        for style_url in iter_kml_descendants(cloned, "styleUrl"):
            dependency_id = style_url_id(style_url.text)
            if dependency_id is None:
                continue
            style_url.text = f"#{map_dependency(dependency_id)}"

    if transform is not None:
        transform(cloned)

    append_parent = target_parent if target_parent is not None else source_parent
    append_parent.append(cloned)
    return cloned


def clone_style_selector_tree(
    *,
    source_root: ET.Element,
    source_id: str,
    clone_id_for: Callable[[str], str],
    cache: MutableMapping[str, str],
    target_parent: ET.Element | None = None,
    transform: Callable[[ET.Element], None] | None = None,
) -> str:
    """Clone one style selector and its StyleMap dependencies using a caller cache."""
    if source_id in cache:
        return cache[source_id]

    clone_id = clone_id_for(source_id)
    cache[source_id] = clone_id

    def remap_dependency(dependency_id: str) -> str:
        """Clone a dependency referenced by the selector being cloned."""
        return clone_style_selector_tree(
            source_root=source_root,
            source_id=dependency_id,
            clone_id_for=clone_id_for,
            cache=cache,
            target_parent=target_parent,
            transform=transform,
        )

    cloned = clone_style_selector_node(
        source_root=source_root,
        source_id=source_id,
        clone_id=clone_id,
        target_parent=target_parent,
        map_dependency=remap_dependency,
        transform=transform,
    )
    if cloned is None:
        cache[source_id] = source_id
        return source_id
    return clone_id


def collect_placemark_style_ids(root: ET.Element) -> set[str]:
    """Collect style IDs referenced directly by retained placemarks."""
    style_ids: set[str] = set()
    for placemark in iter_placemarks(root):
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
        for selector in iter_style_selectors(root):
            if selector.attrib.get("id") not in required:
                continue
            for style_url in iter_kml_descendants(selector, "styleUrl"):
                style_id = style_url_id(style_url.text)
                if style_id is not None and style_id not in required:
                    required.add(style_id)
                    changed = True
    return required


def prune_unused_styles(node: ET.Element, required_style_ids: set[str]) -> int:
    """Remove unused style selectors from a pruned KML tree."""
    removed = 0
    for child in list(node):
        if is_style_selector(child):
            style_id = child.attrib.get("id")
            if style_id and style_id not in required_style_ids:
                node.remove(child)
                removed += 1
            continue
        if child.tag in CONTAINER_TAGS:
            removed += prune_unused_styles(child, required_style_ids)
    return removed


__all__ = [
    "STYLE_SELECTOR_TAGS",
    "clone_style_selector_node",
    "clone_style_selector_tree",
    "collect_placemark_style_ids",
    "collect_style_dependencies",
    "find_style_selector",
    "is_style_selector",
    "iter_style_selectors",
    "iter_style_selectors_with_parent",
    "label_style_scale",
    "prune_unused_styles",
    "resolve_style_selector",
    "sanitize_identifier",
    "set_label_style_scale",
    "unique_style_id",
]
