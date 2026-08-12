"""Block-label style definitions and label entry models."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TypeAlias

from GIS.kmz.kml_tree_mutations import ensure_kml_child, set_child_text
from GIS.kmz.kml_tree_queries import (
    KML,
    iter_kml_children,
)

GX_NS_URI = "http://www.google.com/kml/ext/2.2"
GX = f"{{{GX_NS_URI}}}"

LABEL_STYLE_ID = "BlockLabelStyle50Opaque"
LABEL_STYLE_ID_SMALL = "BlockLabelStyle50OpaqueSmall"
LABEL_STYLE_ID_LINE = "BlockLabelStyle50OpaqueLine"
DEFAULT_LABEL_SCALE = 1.125
SMALL_LABEL_SCALE = 0.95


@dataclass(frozen=True)
class PointLabelEntry:
    """Block-label placemark rendered as a point."""

    block_name: str
    text: str
    scale: float
    point: tuple[float, float]


@dataclass(frozen=True)
class LineLabelEntry:
    """Block-label placemark rendered as an interior guide line."""

    block_name: str
    text: str
    scale: float
    line_coords: tuple[tuple[float, float], tuple[float, float]]


LabelEntry: TypeAlias = PointLabelEntry | LineLabelEntry


def ensure_label_style(container: ET.Element) -> None:
    """Replace the block-label styles with the canonical style set for this helper."""
    for style in list(iter_kml_children(container, "Style")):
        if style.attrib.get("id") in {
            LABEL_STYLE_ID,
            LABEL_STYLE_ID_SMALL,
            LABEL_STYLE_ID_LINE,
            "BlockLabelStyle50Opaque3x",
        }:
            container.remove(style)

    def add_style(style_id: str, scale: float, *, line_visible: bool) -> None:
        """Insert one canonical label style definition at the top of the document container."""
        style = ET.Element(f"{KML}Style", {"id": style_id})
        label_style = ensure_kml_child(style, "LabelStyle")
        set_child_text(label_style, "color", "7fffffff")
        set_child_text(label_style, "scale", f"{scale}")

        icon_style = ensure_kml_child(style, "IconStyle")
        set_child_text(icon_style, "scale", "0")

        line_style = ensure_kml_child(style, "LineStyle")
        set_child_text(
            line_style,
            "color",
            "7fffffff" if line_visible else "00ffffff",
        )
        set_child_text(line_style, "width", "2" if line_visible else "1")
        if line_visible:
            ET.SubElement(line_style, f"{GX}labelVisibility").text = "1"

        poly_style = ensure_kml_child(style, "PolyStyle")
        set_child_text(poly_style, "color", "00ffffff")
        container.insert(0, style)

    add_style(LABEL_STYLE_ID, DEFAULT_LABEL_SCALE, line_visible=False)
    add_style(LABEL_STYLE_ID_SMALL, SMALL_LABEL_SCALE, line_visible=False)
    add_style(LABEL_STYLE_ID_LINE, DEFAULT_LABEL_SCALE, line_visible=True)


def style_for_entry(entry: LabelEntry) -> str:
    """Choose the label style ID for one generated label entry."""
    if isinstance(entry, LineLabelEntry):
        return LABEL_STYLE_ID_LINE
    if entry.scale < DEFAULT_LABEL_SCALE:
        return LABEL_STYLE_ID_SMALL
    return LABEL_STYLE_ID


__all__ = [
    "DEFAULT_LABEL_SCALE",
    "GX",
    "GX_NS_URI",
    "LABEL_STYLE_ID",
    "LABEL_STYLE_ID_LINE",
    "LABEL_STYLE_ID_SMALL",
    "LabelEntry",
    "LineLabelEntry",
    "PointLabelEntry",
    "SMALL_LABEL_SCALE",
    "ensure_label_style",
    "style_for_entry",
]
