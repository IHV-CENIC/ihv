"""KML rendering helpers for vineyard block-label placemarks."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TypeAlias

from GIS.scripts.text_normalization import normalize_text

from GIS.kmz.kmz_label_geometry import parse_coordinates_text

KML_NS_URI = "http://www.opengis.net/kml/2.2"
GX_NS_URI = "http://www.google.com/kml/ext/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"
GX = f"{{{GX_NS_URI}}}"

LABEL_FOLDER_NAME = "Block Labels"
LABEL_STYLE_ID = "BlockLabelStyle50Opaque"
LABEL_STYLE_ID_SMALL = "BlockLabelStyle50OpaqueSmall"
LABEL_STYLE_ID_LINE = "BlockLabelStyle50OpaqueLine"
DEFAULT_LABEL_SCALE = 1.125
SMALL_LABEL_SCALE = 0.95
LABEL_HERE_SUFFIX = " Label Here"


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


def polygon_outer_rings(placemark: ET.Element) -> list[list[tuple[float, float]]]:
    """Return the outer polygon rings for one placemark."""
    rings: list[list[tuple[float, float]]] = []
    for coord in placemark.findall(
        ".//kml:Polygon/kml:outerBoundaryIs/kml:LinearRing/kml:coordinates",
        KML_NS,
    ):
        points = parse_coordinates_text(coord.text)
        if len(points) >= 3:
            rings.append(points)
    return rings


def ensure_label_style(container: ET.Element) -> None:
    """Replace the block-label styles with the canonical style set for this helper."""
    for style in list(container.findall("kml:Style", KML_NS)):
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
        label_style = ET.SubElement(style, f"{KML}LabelStyle")
        ET.SubElement(label_style, f"{KML}color").text = "7fffffff"
        ET.SubElement(label_style, f"{KML}scale").text = f"{scale}"

        icon_style = ET.SubElement(style, f"{KML}IconStyle")
        ET.SubElement(icon_style, f"{KML}scale").text = "0"

        line_style = ET.SubElement(style, f"{KML}LineStyle")
        ET.SubElement(line_style, f"{KML}color").text = (
            "7fffffff" if line_visible else "00ffffff"
        )
        ET.SubElement(line_style, f"{KML}width").text = "2" if line_visible else "1"
        if line_visible:
            ET.SubElement(line_style, f"{GX}labelVisibility").text = "1"

        poly_style = ET.SubElement(style, f"{KML}PolyStyle")
        ET.SubElement(poly_style, f"{KML}color").text = "00ffffff"
        container.insert(0, style)

    add_style(LABEL_STYLE_ID, DEFAULT_LABEL_SCALE, line_visible=False)
    add_style(LABEL_STYLE_ID_SMALL, SMALL_LABEL_SCALE, line_visible=False)
    add_style(LABEL_STYLE_ID_LINE, DEFAULT_LABEL_SCALE, line_visible=True)


def remove_existing_label_folder(container: ET.Element) -> None:
    """Remove any existing ``Block Labels`` folders recursively."""

    def walk(parent: ET.Element) -> None:
        """Traverse descendants and remove matching label folders in place."""
        for child in list(parent):
            if child.tag != f"{KML}Folder":
                walk(child)
                continue

            name_el = child.find("kml:name", KML_NS)
            name = normalize_text(name_el.text if name_el is not None else "")
            if name == LABEL_FOLDER_NAME:
                parent.remove(child)
                continue

            walk(child)

    walk(container)


def extract_manual_point_overrides(container: ET.Element) -> dict[str, tuple[float, float]]:
    """Collect and remove temporary ``<Block> Label Here`` anchor placemarks."""
    overrides: dict[str, tuple[float, float]] = {}

    def walk(parent: ET.Element) -> None:
        """Traverse descendants, capturing and deleting manual label-anchor placemarks."""
        for child in list(parent):
            if child.tag == f"{KML}Placemark":
                name_el = child.find("kml:name", KML_NS)
                name = normalize_text(name_el.text if name_el is not None else "")
                if name.endswith(LABEL_HERE_SUFFIX):
                    block_name = normalize_text(name[: -len(LABEL_HERE_SUFFIX)])
                    point_el = child.find("kml:Point/kml:coordinates", KML_NS)
                    points = parse_coordinates_text(
                        point_el.text if point_el is not None else ""
                    )
                    if block_name and points:
                        overrides[block_name] = points[0]
                    parent.remove(child)
                continue

            walk(child)

    walk(container)
    return overrides


def style_for_entry(entry: LabelEntry) -> str:
    """Choose the label style ID for one generated label entry."""
    if isinstance(entry, LineLabelEntry):
        return LABEL_STYLE_ID_LINE
    if entry.scale < DEFAULT_LABEL_SCALE:
        return LABEL_STYLE_ID_SMALL
    return LABEL_STYLE_ID


def add_block_label_folder(container: ET.Element, labels: list[LabelEntry]) -> None:
    """Append the generated ``Block Labels`` folder and its placemarks."""
    folder = ET.SubElement(container, f"{KML}Folder")
    ET.SubElement(folder, f"{KML}name").text = LABEL_FOLDER_NAME

    for entry in labels:
        block_name = entry.block_name
        text = entry.text
        placemark = ET.SubElement(folder, f"{KML}Placemark")
        ET.SubElement(placemark, f"{KML}name").text = text
        ET.SubElement(placemark, f"{KML}styleUrl").text = f"#{style_for_entry(entry)}"
        ET.SubElement(placemark, f"{KML}description").text = f"Block label for {block_name}"

        if isinstance(entry, LineLabelEntry):
            line = ET.SubElement(placemark, f"{KML}LineString")
            ET.SubElement(line, f"{KML}tessellate").text = "1"
            (lon1, lat1), (lon2, lat2) = entry.line_coords
            ET.SubElement(
                line, f"{KML}coordinates"
            ).text = f"{lon1:.9f},{lat1:.9f},0 {lon2:.9f},{lat2:.9f},0"
        else:
            lon, lat = entry.point
            point = ET.SubElement(placemark, f"{KML}Point")
            ET.SubElement(point, f"{KML}coordinates").text = f"{lon:.9f},{lat:.9f},0"


__all__ = [
    "DEFAULT_LABEL_SCALE",
    "GX",
    "GX_NS_URI",
    "KML",
    "KML_NS",
    "KML_NS_URI",
    "LABEL_FOLDER_NAME",
    "LABEL_HERE_SUFFIX",
    "LABEL_STYLE_ID",
    "LABEL_STYLE_ID_LINE",
    "LABEL_STYLE_ID_SMALL",
    "LabelEntry",
    "LineLabelEntry",
    "PointLabelEntry",
    "SMALL_LABEL_SCALE",
    "add_block_label_folder",
    "ensure_label_style",
    "extract_manual_point_overrides",
    "polygon_outer_rings",
    "remove_existing_label_folder",
    "style_for_entry",
]
