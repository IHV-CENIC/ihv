"""Regression tests for KMZ point extraction and se0x sensor row expansion."""

from __future__ import annotations

import runpy
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "GIS" / "scripts" / "enrich_sensor_sheet_kmz.py")
)

expand_se0x_sensor_rows = SCRIPT_GLOBALS["expand_se0x_sensor_rows"]
extract_fix_quality = SCRIPT_GLOBALS["extract_fix_quality"]
format_kmz_points = SCRIPT_GLOBALS["format_kmz_points"]
load_kmz_points = SCRIPT_GLOBALS["load_kmz_points"]


def write_kmz_doc(tmp_path: Path, name: str, doc_kml: str) -> Path:
    """Write a minimal KMZ archive with one ``doc.kml`` payload for parser tests."""
    kmz_path = tmp_path / name
    with zipfile.ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", doc_kml)
    return kmz_path


def expected_kmz_point() -> dict[str, object]:
    """Return the normalized placemark shape shared by XML and regex loaders."""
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
        tmp_path,
        "valid.kmz",
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<kml xmlns=\"http://www.opengis.net/kml/2.2\">\n"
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


def test_load_kmz_points_falls_back_to_regex_parse(tmp_path: Path) -> None:
    """Fall back to the regex parser when the KMZ KML payload is not well-formed XML."""
    kmz_path = write_kmz_doc(
        tmp_path,
        "fallback.kmz",
        "not-xml\n"
        "<Placemark>\n"
        "  <name>SE0X-LS-2 Sensor 1</name>\n"
        "  <description>Fix Quality: RTK\neuid=a840418ea85dcd91</description>\n"
        "  <Point>\n"
        "    <coordinates>-122.890492766,38.460195178,0</coordinates>\n"
        "  </Point>\n"
        "</Placemark>\n",
    )

    assert load_kmz_points(kmz_path) == [expected_kmz_point()]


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
