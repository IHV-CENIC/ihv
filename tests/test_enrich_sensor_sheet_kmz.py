"""Regression tests for KMZ point extraction and se0x sensor row expansion."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from GIS.kmz.kml_text_helpers import extract_fix_quality
from GIS.scripts import enrich_sensor_sheet_kmz
from GIS.scripts.enrich_sensor_sheet_kmz import (
    expand_se0x_sensor_rows,
    format_kmz_points,
)
from GIS.scripts.enrich_sensor_sheet_kmz_points import load_kmz_points
from tests.kmz_test_support import write_kmz_doc


def expected_kmz_point() -> dict[str, object]:
    """Return the normalized placemark shape loaded from a KMZ point."""
    return {
        "name": "SE0X-LS-2 Sensor 1",
        "name_upper": "SE0X-LS-2 SENSOR 1",
        "search_text": "SE0X-LS-2 SENSOR 1 FIX QUALITY: RTK EUID=A840418EA85DCD91",
        "description": "Fix Quality: RTK euid=a840418ea85dcd91",
        "fix_quality": "RTK",
        "euid": "a840418ea85dcd91",
        "lat": 38.460195178,
        "lon": -122.890492766,
        "parent_name": "SE0X-LS-2",
        "parent_name_upper": "SE0X-LS-2",
        "sensor_number": 1,
        "is_photo": False,
    }


def test_load_kmz_points_parses_xml_point_placemarks(tmp_path: Path) -> None:
    """Parse KMZ point placemarks through the primary XML loader path."""
    kmz_path = write_kmz_doc(
        tmp_path / "valid.kmz",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        "  <Document>\n"
        "    <Placemark>\n"
        "      <name>SE0X-LS-2 Sensor 1</name>\n"
        "      <description>Fix Quality: RTK\neuid=a840418ea85dcd91</description>\n"
        "      <Point>\n"
        "        <coordinates>-122.890492766,38.460195178,0</coordinates>\n"
        "      </Point>\n"
        "    </Placemark>\n"
        "  </Document>\n"
        "</kml>\n",
    )

    assert load_kmz_points(kmz_path) == [expected_kmz_point()]


def test_load_kmz_points_rejects_malformed_doc_kml(tmp_path: Path) -> None:
    """Reject malformed KML instead of partially parsing it through a regex fallback."""
    kmz_path = write_kmz_doc(
        tmp_path / "malformed.kmz",
        "not-xml\n"
        "<Placemark>\n"
        "  <name>SE0X-LS-2 Sensor 1</name>\n"
        "  <description>Fix Quality: RTK\neuid=a840418ea85dcd91</description>\n"
        "  <Point>\n"
        "    <coordinates>-122.890492766,38.460195178,0</coordinates>\n"
        "  </Point>\n"
        "</Placemark>\n",
    )

    with pytest.raises(ET.ParseError):
        load_kmz_points(kmz_path)


def test_format_kmz_points_labels_multiple_matches() -> None:
    """Render multiple KMZ matches into one labeled coordinate summary string."""
    rendered = format_kmz_points(
        [
            {
                "name": "SE0X-LS-1 A",
                "name_upper": "SE0X-LS-1 A",
                "search_text": "SE0X-LS-1 A",
                "lat": 38.462125325,
                "lon": -122.898494148,
                "is_photo": False,
            },
            {
                "name": "SE0X-LS-1 B",
                "name_upper": "SE0X-LS-1 B",
                "search_text": "SE0X-LS-1 B",
                "lat": 38.462136219,
                "lon": -122.89849546,
                "is_photo": False,
            },
        ],
        canonical_name="SE0X-LS-1",
        gis_device_name="SE0X-LS-1",
    )

    assert rendered == (
        "SE0X-LS-1 A: lat=38.462125325, lon=-122.898494148 | "
        "SE0X-LS-1 B: lat=38.462136219, lon=-122.89849546"
    )


def test_extract_fix_quality_prefers_fix_quality_line() -> None:
    """Prefer the explicit Fix Quality line over looser description text."""
    description = "SE0X-LS-2\nupslope\nFix Quality: RTK 12/17\neuid=a840418ea85dcd91"

    assert extract_fix_quality(description) == "RTK 12/17"


def test_expand_se0x_sensor_rows_adds_child_rows() -> None:
    """Expand one quad-sensor parent row into its child sensor rows."""
    parent_row = {
        "Device Name": "SE0X-LS-2",
        "Block": "Ca",
        "Label": "Soil Sensor (Quad) - Ca",
        "Description": "SenseEdge LoRaWAN environmental sensor node - Quad Version",
        "Slope": "upslope",
        "Fix": "",
        "IDB Device Name": "SE0X-LS-2",
        "euid": "a840418ea85dcd91",
        "Thingsboard coords": "",
        "kmz coords": "",
    }
    placemarks = [
        {
            "name": "SE0X-LS-2 Sensor 1",
            "name_upper": "SE0X-LS-2 SENSOR 1",
            "search_text": "SE0X-LS-2 SENSOR 1",
            "parent_name": "SE0X-LS-2",
            "sensor_number": 1,
            "is_photo": False,
            "lat": 38.460195178,
            "lon": -122.890492766,
        },
        {
            "name": "SE0X-LS-2 Sensor 2",
            "name_upper": "SE0X-LS-2 SENSOR 2",
            "search_text": "SE0X-LS-2 SENSOR 2",
            "parent_name": "SE0X-LS-2",
            "sensor_number": 2,
            "is_photo": False,
            "lat": 38.460185605,
            "lon": -122.890499908,
        },
        {
            "name": "SE0X-LS-2 Sensor 3",
            "name_upper": "SE0X-LS-2 SENSOR 3",
            "search_text": "SE0X-LS-2 SENSOR 3",
            "parent_name": "SE0X-LS-2",
            "sensor_number": 3,
            "is_photo": False,
            "lat": 38.460166888,
            "lon": -122.890513029,
        },
        {
            "name": "SE0X-LS-2 Sensor 4",
            "name_upper": "SE0X-LS-2 SENSOR 4",
            "search_text": "SE0X-LS-2 SENSOR 4",
            "parent_name": "SE0X-LS-2",
            "sensor_number": 4,
            "is_photo": False,
            "lat": 38.460156752,
            "lon": -122.890520349,
        },
    ]

    expanded = expand_se0x_sensor_rows([parent_row], placemarks=placemarks)

    names = [row["Device Name"] for row in expanded]
    assert names == [
        "SE0X-LS-2",
        "SE0X-LS-2 Sensor 1",
        "SE0X-LS-2 Sensor 2",
        "SE0X-LS-2 Sensor 3",
        "SE0X-LS-2 Sensor 4",
    ]
    for child in expanded[1:]:
        assert child["Block"] == "Ca"
        assert child["Fix"] == ""
        assert child["Thingsboard coords"] == ""
        assert child["kmz coords"] == ""
        assert child["Label"].startswith("Soil Sensor (Quad) - Ca Sensor")


def test_sheet_matching_owner_uses_direct_kmz_point_loader() -> None:
    """Keep KMZ archive parsing and normalized point operations out of sheet matching."""

    matching_source = Path(enrich_sensor_sheet_kmz.__file__).read_text(encoding="utf-8")
    point_source = Path(enrich_sensor_sheet_kmz.__file__).with_name(
        "enrich_sensor_sheet_kmz_points.py"
    )

    assert "from GIS.scripts.enrich_sensor_sheet_kmz_points import (" in matching_source
    for retired_definition in (
        "build_point_placemark",
        "parse_point_placemarks",
        "load_kmz_points",
        "dedupe_points",
        "point_sort_key",
    ):
        assert f"def {retired_definition}" not in matching_source
        assert f"def {retired_definition}" in point_source.read_text(encoding="utf-8")
