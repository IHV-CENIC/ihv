"""Regression tests for the sensor-sheet enrichment helper script."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "tmp" / "enrich_sensor_sheet.py"))

apply_inventory_record = SCRIPT_GLOBALS["apply_inventory_record"]
enrich_row = SCRIPT_GLOBALS["enrich_row"]
format_kmz_points = SCRIPT_GLOBALS["format_kmz_points"]
expand_se0x_sensor_rows = SCRIPT_GLOBALS["expand_se0x_sensor_rows"]
extract_fix_quality = SCRIPT_GLOBALS["extract_fix_quality"]
infer_block_from_coords = SCRIPT_GLOBALS["infer_block_from_coords"]
inventory_record_by_eui = SCRIPT_GLOBALS["inventory_record_by_eui"]
match_inventory_record = SCRIPT_GLOBALS["match_inventory_record"]
merge_rows_with_inventory = SCRIPT_GLOBALS["merge_rows_with_inventory"]
unique_inventory_name_map = SCRIPT_GLOBALS["unique_inventory_name_map"]


FIELDNAMES = [
    "Device Name",
    "Block",
    "Description",
    "Match with EUI",
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "kmz coords",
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


def inventory_records() -> list[dict[str, str]]:
    """Return a small mixed-brand inventory sample for enrichment matching tests."""
    return [
        {
            "brand": "Dragino",
            "inventory_name": "SDI-12-LS-US915-2 ( TEROS 22 )",
            "base_name": "SDI-12-LS-US915-2",
            "serial_number": "LA666053627",
            "dev_eui": "a8404166ab5c5efb",
            "description": (
                "LoRaWAN SDI-12 interface node for soil matric sensor (US915 band)."
            ),
            "family_key": "SDI-12-LS-US915",
        },
        {
            "brand": "Dragino",
            "inventory_name": "SDI-12-LS-US915-3 ( ATMOS 41 )",
            "base_name": "SDI-12-LS-US915-3",
            "serial_number": "LA666050814",
            "dev_eui": "a8404185fc5c53fe",
            "description": (
                "LoRaWAN SDI-12 interface node for ATMOS 41 weather station (US915 band)."
            ),
            "family_key": "SDI-12-LS-US915",
        },
        {
            "brand": "Milesight",
            "inventory_name": "EM300-DI-US915 Pulse Counter",
            "base_name": "EM300-DI-US915 Pulse Counter",
            "serial_number": "6136F2067622430",
            "dev_eui": "24e124136f206762",
            "description": "Milesight EM300-DI dry-contact / pulse-counter sensor (LoRaWAN).",
            "family_key": "EM300-DI-US915 Pulse Counter",
        },
    ]


def test_match_inventory_record_uses_exact_eui_over_stale_name() -> None:
    """Prefer an exact EUI match even when the stored device name is stale."""
    records = inventory_records()
    all_by_eui = inventory_record_by_eui(records)
    unique_names = unique_inventory_name_map(records)
    remaining_by_eui = dict(all_by_eui)

    record = match_inventory_record(
        {
            "Device Name": "SDI-12-LS-US915-c5efb",
            "Match with EUI": "c5efb",
            "IDB Device Name": "SDI-12-LS-US915-3",
            "euid": "a8404166ab5c5efb",
        },
        all_by_eui=all_by_eui,
        unique_name_records=unique_names,
        remaining_by_eui=remaining_by_eui,
    )

    assert record is not None
    assert record["inventory_name"] == "SDI-12-LS-US915-2 ( TEROS 22 )"


def test_apply_inventory_record_updates_placeholder_hint_and_description() -> None:
    """Replace placeholder fields with the matched inventory record details."""
    updated = apply_inventory_record(
        {
            "Device Name": "SDI-12-LS-US915-###",
            "Block": "",
            "Description": (
                "LoRaWAN SDI-12 interface node for soil matric sensor (US915 band)."
            ),
            "Match with EUI": "not seen",
            "IDB Device Name": "",
            "euid": "",
        },
        inventory_records()[1],
    )

    assert updated["IDB Device Name"] == "SDI-12-LS-US915-3 ( ATMOS 41 )"
    assert updated["euid"] == "a8404185fc5c53fe"
    assert updated["Match with EUI"] == "c53fe"
    assert updated["Description"] == (
        "LoRaWAN SDI-12 interface node for ATMOS 41 weather station (US915 band)."
    )


def test_merge_rows_with_inventory_appends_missing_records() -> None:
    """Append unmatched inventory rows after enriching the existing sensor-sheet rows."""
    merged = merge_rows_with_inventory(
        rows=[
            {
                "Device Name": "SDI-12-LS-US915-c5efb",
                "Block": "I",
                "Description": (
                    "LoRaWAN SDI-12 interface node for soil matric sensor (US915 band)."
                ),
                "Match with EUI": "c5efb",
                "IDB Device Name": "",
                "euid": "",
                "Thingsboard coords": "",
                "kmz coords": "",
            }
        ],
        fieldnames=FIELDNAMES,
        inventory_records=inventory_records(),
    )

    assert len(merged) == 3
    assert merged[0]["IDB Device Name"] == "SDI-12-LS-US915-2 ( TEROS 22 )"
    assert merged[1]["Device Name"] == "SDI-12-LS-US915-3 ( ATMOS 41 )"
    assert merged[2]["Device Name"] == "EM300-DI-US915 Pulse Counter"
    assert merged[2]["euid"] == "24e124136f206762"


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
