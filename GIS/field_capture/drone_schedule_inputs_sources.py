"""Load sensor and live PostGIS data for field-capture schedule planning."""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping

from GIS.kmz.kml_style_helpers import resolve_style_selector
from GIS.kmz.kml_tree_queries import child_text, iter_kml_children
from GIS.scripts.text_normalization import normalize_optional_text
from ingestion.spatial.gis_reference_archive import DEFAULT_GIS_REFERENCE_ID
from ingestion.catalog.live_catalog import LiveCatalogStore


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
GIS_DIR = FIELD_CAPTURE_DIR.parent
SENSOR_CSV = GIS_DIR / "IHV Sensors.csv"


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
            block = normalize_optional_text(str(row.get("Block") or ""))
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
    """Extract acreage and style metadata from the canonical PostGIS reference.

    Returns:
        A block-name keyed mapping containing acreage, raw style data, derived style class, and
        observed placemark counts for retained blocks.
    """

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            cursor.execute(
                f"select boundary_name from {store.schema}.map_catalog_boundaries "
                "where boundary_type = %s order by boundary_name",
                ("vineyard_block",),
            )
            boundary_names = {normalize_optional_text(row[0]) for row in cursor.fetchall()}
            cursor.execute(
                f"select feature_name, container_path, style_url, record "
                f"from {store.schema}.map_catalog_gis_features "
                "where archive_id = %s and feature_kind in ('Polygon', 'MultiPolygon') "
                "order by feature_id",
                (DEFAULT_GIS_REFERENCE_ID,),
            )
            features = cursor.fetchall()
            cursor.execute(
                f"select record from {store.schema}.map_catalog_gis_archives "
                "where archive_id = %s",
                (DEFAULT_GIS_REFERENCE_ID,),
            )
            archive_row = cursor.fetchone()
    finally:
        store.close()
    if not archive_row:
        raise ValueError("PostGIS GIS reference archive is not loaded")

    document = ET.Element("{http://www.opengis.net/kml/2.2}Document")
    for style_record in archive_row[0].get("styles", []):
        xml = style_record.get("xml")
        if xml:
            document.append(ET.fromstring(xml))

    placemark_counts: dict[tuple[str, ...], int] = defaultdict(int)
    for _name, container_path, _style_url, _record in features:
        placemark_counts[tuple(container_path)] += 1
    blocks: dict[str, dict[str, Any]] = {}
    for feature_name, container_path, style_url, record in features:
        block_name = normalize_optional_text(feature_name)
        if not block_name or block_name not in boundary_names or block_name in blocks:
            continue
        style = parse_style_color(document, str(style_url or ""))
        simple_data_values = {
            str(item.get("name") or ""): str(item.get("value") or "").strip()
            for item in record.get("extended_data", [])
            if item.get("name")
        }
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
            "placemark_count": placemark_counts[tuple(container_path)],
        }
    return dict(sorted(blocks.items()))


__all__ = ["classify_style", "parse_blocks", "parse_sensor_blocks", "parse_style_color"]
