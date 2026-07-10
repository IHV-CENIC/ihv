"""Load sensor and KML source data for field-capture schedule planning.

The planning CLI uses these helpers to normalize the checked-in sensor CSV and KML block
geometry into stable source records. Schedule calibration and cached payload assembly remain in
``analyze_drone_schedule_inputs``.
"""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping

from GIS.kmz.kml_style_helpers import resolve_style_selector
from GIS.kmz.kml_tree_helpers import (
    child_text,
    has_multi_geometry,
    iter_kml_children,
    iter_kml_descendants,
    placemark_style_url,
    visible_name,
)
from GIS.scripts.text_normalization import normalize_block


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
GIS_DIR = FIELD_CAPTURE_DIR.parent
SENSOR_CSV = GIS_DIR / "IHV Sensors.csv"
KMZ_DOC = FIELD_CAPTURE_DIR / "IHV_doc.kml"


def parse_sensor_blocks() -> dict[str, list[str]]:
    """Load current sensor-to-block assignments from the GIS CSV export.

    Returns:
        A block-name keyed mapping of installed sensor device names, excluding empty rows and
        the non-vineyard ``Office`` entry.
    """

    by_block: dict[str, list[str]] = defaultdict(list)
    with SENSOR_CSV.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            block = normalize_block(str(row.get("Block") or ""))
            device_name = str(row.get("Device Name") or "").strip()
            if not block or not device_name or block.lower() == "office":
                continue
            by_block[block].append(device_name)
    return dict(sorted(by_block.items()))


def parse_style_color(document: ET.Element, style_url: str) -> dict[str, Any]:
    """Resolve line and polygon colors for a KML style reference.

    Args:
        document: KML ``Document`` element that owns the style definitions.
        style_url: Style or style-map reference from a placemark.

    Returns:
        A mapping containing normalized line color, polygon color, and fill values. Returns an
        empty mapping when the referenced style cannot be resolved.
    """

    style = resolve_style_selector(document, style_url)
    if style is None:
        return {}
    line_style = next(iter_kml_children(style, "LineStyle"), None)
    poly_style = next(iter_kml_children(style, "PolyStyle"), None)
    return {
        "line_color": child_text(line_style, "color").strip()
        if line_style is not None
        else "",
        "poly_color": child_text(poly_style, "color").strip()
        if poly_style is not None
        else "",
        "fill": child_text(poly_style, "fill").strip() if poly_style is not None else "",
    }


def classify_style(style: Mapping[str, Any]) -> str:
    """Bucket a resolved KML style into schedule-planning categories.

    Args:
        style: Style dictionary returned by :func:`parse_style_color`.

    Returns:
        One of ``red-outline``, ``green-shaded``, or ``other``.
    """

    line_color = str(style.get("line_color") or "").lower()
    poly_color = str(style.get("poly_color") or "").lower()
    fill = str(style.get("fill") or "")
    if line_color == "ff0000ff" and fill == "0":
        return "red-outline"
    if line_color in {"ff06ff21", "ff00f600"} or poly_color in {
        "80ffff20",
        "8006ff21",
        "8000ff14",
    }:
        return "green-shaded"
    return "other"


def parse_blocks() -> dict[str, dict[str, Any]]:
    """Extract acreage and style metadata from the checked-in KML document.

    Returns:
        A block-name keyed mapping containing acreage, raw style data, derived style class, and
        observed placemark counts for retained blocks.
    """

    tree = ET.parse(KMZ_DOC)
    root = tree.getroot()
    blocks: dict[str, dict[str, Any]] = {}
    documents = (
        document
        for folder in iter_kml_children(root, "Folder")
        for document in iter_kml_children(folder, "Document")
    )
    for document in documents:
        placemarks = list(iter_kml_children(document, "Placemark"))
        if not placemarks:
            continue

        block_placemark = None
        for placemark in placemarks:
            name = normalize_block(visible_name(placemark))
            if not name:
                continue
            if "/" in name or name.lower().startswith("photo "):
                continue
            if any(char.isdigit() for char in name) or len(name) <= 12:
                pass
            if name.endswith(".kml"):
                continue
            if has_multi_geometry(placemark):
                block_placemark = placemark
                break
        if block_placemark is None:
            continue

        block_name = normalize_block(visible_name(block_placemark))
        if not block_name:
            continue

        style = parse_style_color(document, placemark_style_url(block_placemark))
        simple_data_values: dict[str, str] = {}
        for simple_data in iter_kml_descendants(block_placemark, "SimpleData"):
            key = str(simple_data.get("name") or "")
            if not key:
                continue
            simple_data_values[key] = (simple_data.text or "").strip()

        acres_text = (
            simple_data_values.get("Acres_Calc")
            or simple_data_values.get("ACRAREA")
            or simple_data_values.get("ACRES")
            or ""
        )
        try:
            acres = float(acres_text)
        except ValueError:
            acres = 0.0

        blocks[block_name] = {
            "acres": acres,
            "style": style,
            "style_class": classify_style(style),
            "placemark_count": len(placemarks),
        }
    return dict(sorted(blocks.items()))


__all__ = ["classify_style", "parse_blocks", "parse_sensor_blocks", "parse_style_color"]
