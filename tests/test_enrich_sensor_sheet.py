"""Regression tests for the sensor-sheet enrichment helper script."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "GIS" / "scripts" / "enrich_sensor_sheet.py"))
UPDATE_CSV_GLOBALS = runpy.run_path(str(REPO_ROOT / "dashboard" / "update_csv_locations.py"))

apply_canonical_locations = UPDATE_CSV_GLOBALS["apply_canonical_locations"]
ensure_fieldnames = SCRIPT_GLOBALS["ensure_fieldnames"]
enrich_row = SCRIPT_GLOBALS["enrich_row"]
extract_thingsboard_coordinates = SCRIPT_GLOBALS["extract_thingsboard_coordinates"]
format_coordinate_pair = SCRIPT_GLOBALS["format_coordinate_pair"]
infer_block_from_coords = SCRIPT_GLOBALS["infer_block_from_coords"]


CURRENT_SENSOR_CSV_HEADERS = [
    "Device Name",
    "Block",
    "Label",
    "Description",
    "Slope",
    "Fix",
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "kmz coords",
    "Nearest block (thingsboard)",
    "Nearest block (kmz)",
]

SAMPLE_BLOCK_POLYGONS = {
    "B North": [
        [
            (-122.8950, 38.4638),
            (-122.8938, 38.4638),
            (-122.8938, 38.4617),
            (-122.8950, 38.4617),
            (-122.8950, 38.4638),
        ]
    ],
    "Ca": [
        [
            (-122.8910, 38.4608),
            (-122.8900, 38.4608),
            (-122.8900, 38.4598),
            (-122.8910, 38.4598),
            (-122.8910, 38.4608),
        ]
    ],
}

SAMPLE_BLOCK_BOUNDS = {
    "B North": [(-122.8950, -122.8938, 38.4617, 38.4638)],
    "Ca": [(-122.8910, -122.8900, 38.4598, 38.4608)],
}


def test_ensure_fieldnames_preserves_current_sensor_csv_header_contract() -> None:
    """Keep the maintained GIS sensor CSV header list stable under enrichment rewrites."""
    assert ensure_fieldnames(list(CURRENT_SENSOR_CSV_HEADERS)) == CURRENT_SENSOR_CSV_HEADERS


def test_ensure_fieldnames_preserves_unmanaged_extra_headers() -> None:
    """Preserve extra input headers once they are no longer a named compatibility case."""
    fieldnames = [*CURRENT_SENSOR_CSV_HEADERS, "Nearest block suggestion"]

    assert ensure_fieldnames(fieldnames) == fieldnames


def test_shared_coordinate_formatter_keeps_sheet_helpers_aligned() -> None:
    """Keep canonical coordinate formatting aligned across enrichment and CSV updates."""
    rows = [
        {
            "Device Name": "SE01-LS-1",
            "kmz coords": "",
            "Nearest block (kmz)": "",
        }
    ]

    apply_canonical_locations(
        rows,
        {
            "SE01-LS-1": {
                "latitude": 38.462125325,
                "longitude": -122.898494148,
                "block": "Ca",
            }
        },
    )

    assert format_coordinate_pair(
        lat=38.462125325,
        lon=-122.898494148,
    ) == "lat=38.462125325, lon=-122.898494148"
    assert rows[0]["kmz coords"] == "lat=38.462125325, lon=-122.898494148"
    assert rows[0]["Nearest block (kmz)"] == "Ca"


def test_extract_thingsboard_coordinates_requires_canonical_keys() -> None:
    """Require canonical latitude/longitude keys when extracting ThingsBoard coordinates."""
    assert extract_thingsboard_coordinates(
        {"latitude": 38.462125325, "longitude": -122.898494148}
    ) == "lat=38.462125325, lon=-122.898494148"
    assert extract_thingsboard_coordinates(
        {"lat": 38.462125325, "lon": -122.898494148}
    ) == ""


def test_enrich_row_uses_se0x_parent_placemark_for_parent_row() -> None:
    """Use the parent SE0X placemark coordinates when enriching the parent sensor row."""
    enriched = enrich_row(
        {
            "Device Name": "SE0X-LS-2",
            "Block": "Ca",
            "Description": "",
            "Match with EUI": "",
            "IDB Device Name": "SE0X-LS-2",
            "euid": "a840418ea85dcd91",
            "Thingsboard coords": "",
            "kmz coords": "",
        },
        thingsboard_by_name={},
        thingsboard_by_dev_eui={},
        kmz_placemarks=[
            {
                "name": "SE0X-LS-2",
                "name_upper": "SE0X-LS-2",
                "search_text": "SE0X-LS-2 FIX QUALITY RTK",
                "lat": 38.460175551,
                "lon": -122.890505328,
                "fix_quality": "RTK",
                "is_photo": False,
                "parent_name": "SE0X-LS-2",
                "parent_name_upper": "SE0X-LS-2",
                "sensor_number": None,
            },
            {
                "name": "SE0X-LS-2 Sensor 2",
                "name_upper": "SE0X-LS-2 SENSOR 2",
                "search_text": "SE0X-LS-2 SENSOR 2 FIX QUALITY RTK",
                "lat": 38.460185605,
                "lon": -122.890499908,
                "fix_quality": "RTK",
                "is_photo": False,
                "parent_name": "SE0X-LS-2",
                "parent_name_upper": "SE0X-LS-2",
                "sensor_number": 2,
            },
        ],
        block_polygons=SAMPLE_BLOCK_POLYGONS,
        block_bounds=SAMPLE_BLOCK_BOUNDS,
    )

    assert enriched["kmz coords"] == "lat=38.460175551, lon=-122.890505328"


def test_infer_block_from_coords_uses_direct_inventory_rows_only() -> None:
    """Infer a block only from direct inventory row coordinates, not unrelated records."""
    inferred = infer_block_from_coords(
        {
            "Device Name": "EM500-CO2-915M-5",
            "Block": "",
            "IDB Device Name": "EM500-CO2-915M-5",
            "Thingsboard coords": "lat=38.463355, lon=-122.894541",
            "kmz coords": "",
        },
        block_polygons=SAMPLE_BLOCK_POLYGONS,
        block_bounds=SAMPLE_BLOCK_BOUNDS,
    )

    assert inferred == "B North"


def test_enrich_row_populates_requested_columns() -> None:
    """Populate the requested ThingsBoard, KMZ, and nearest-block enrichment columns."""
    enriched = enrich_row(
        {
            "Device Name": "SE01-LS-dd933",
            "Block": "F ",
            "Description": "LoRaWAN soil/environment sensor node",
            "Match with EUI": "dd933",
            "IDB Device Name": "SE01-LS-4",
            "euid": "a840412f365dd933",
            "Thingsboard coords": "",
            "kmz coords": "",
            "Nearest block (thingsboard)": "",
            "Nearest block (kmz)": "",
        },
        thingsboard_by_name={},
        thingsboard_by_dev_eui={
            "a840412f365dd933": {
                "device_name": "SE01-LS-4",
                "dev_eui": "a840412f365dd933",
                "thingsboard_coords": "lat=38.462, lon=-122.894",
            }
        },
        kmz_placemarks=[
            {
                "name": "SE01-LS-??? DD933",
                "name_upper": "SE01-LS-??? DD933",
                "search_text": "SE01-LS-??? DD933 FIX QUALITY RTK",
                "lat": 38.462,
                "lon": -122.894,
                "is_photo": False,
            }
        ],
        block_polygons=SAMPLE_BLOCK_POLYGONS,
        block_bounds=SAMPLE_BLOCK_BOUNDS,
    )

    assert enriched["IDB Device Name"] == "SE01-LS-4"
    assert enriched["euid"] == "a840412f365dd933"
    assert enriched["Thingsboard coords"] == "lat=38.462, lon=-122.894"
    assert enriched["kmz coords"] == "SE01-LS-??? DD933: lat=38.462, lon=-122.894"
    assert enriched["Nearest block (thingsboard)"] == "B North (contains coords)"
    assert enriched["Nearest block (kmz)"] == "B North (contains coords)"
