"""Regression tests for the sensor-sheet inventory enrichment helpers."""

from __future__ import annotations

from pathlib import Path

from GIS.scripts import enrich_sensor_sheet_inventory as inventory_owner
from GIS.scripts.enrich_sensor_sheet_inventory import (
    load_inventory_records,
    merge_rows_with_inventory,
    _inventory_record_by_eui as inventory_record_by_eui,
    _match_inventory_record as match_inventory_record,
    _unique_inventory_name_map as unique_inventory_name_map,
    _apply_inventory_record as apply_inventory_record,
)
from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity


REPO_ROOT = Path(__file__).resolve().parents[3]
ENRICHMENT_COMMAND = REPO_ROOT / "GIS" / "scripts" / "enrich_sensor_sheet.py"


FIELDNAMES = [
    "Device Name",
    "Block",
    "Description",
    "Match with EUI",
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "PostGIS coords",
]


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
            "inventory_name": "EM500-PP-915M preassure",
            "base_name": "EM500-PP-915M preassure",
            "serial_number": "6126E4714776503",
            "dev_eui": "24e124126e471477",
            "description": "Milesight EM500 pipe-pressure sensor (LoRaWAN).",
            "family_key": "EM500-PP-915M preassure",
        },
    ]


def test_match_inventory_record_uses_exact_eui_without_replacing_deployed_name() -> None:
    """Use exact EUI evidence while retaining the deployed name across workbook drift."""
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

    updated = apply_inventory_record(
        {
            "Device Name": "SDI-12-LS-US915-3",
            "IDB Device Name": "SDI-12-LS-US915-3 ( ATMOS 41 )",
            "euid": "a8404166ab5c5efb",
        },
        record,
    )
    assert updated["IDB Device Name"] == "SDI-12-LS-US915-3 ( ATMOS 41 )"
    assert updated["euid"] == "a8404166ab5c5efb"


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
                "PostGIS coords": "",
            }
        ],
        fieldnames=FIELDNAMES,
        inventory_records=inventory_records(),
    )

    assert len(merged) == 3
    assert merged[0]["IDB Device Name"] == "SDI-12-LS-US915-2 ( TEROS 22 )"
    assert merged[1]["Device Name"] == "SDI-12-LS-US915-3 ( ATMOS 41 )"
    assert merged[2]["Device Name"] == "EM500-PP-915M preassure"
    assert merged[2]["euid"] == "24e124126e471477"


def test_non_ihv_devices_are_excluded_by_name_and_immutable_eui() -> None:
    """Keep other-location and undeployed devices out even when a live name changes."""

    assert is_ignored_sensor_identity(device_name="RS485-LS-US915")
    assert is_ignored_sensor_identity(device_name=" WT201-915M ")
    assert is_ignored_sensor_identity(dev_eui="A84041E1AD5C46F8")
    assert is_ignored_sensor_identity(dev_eui="24-E1-24-71-5D-48-32-00")
    assert is_ignored_sensor_identity(device_name="EM300-DI")
    assert is_ignored_sensor_identity(
        device_name="EM300-DI-US915 Pulse Counter",
        dev_eui="24e124136f206762",
    )
    assert not is_ignored_sensor_identity(
        device_name="SE01-LS-1",
        dev_eui="a8404166ab5c5efb",
    )


def test_checked_in_inventory_loader_omits_other_location_devices() -> None:
    """Preserve source workbook rows while omitting them from operational enrichment."""

    records = load_inventory_records(Path("GIS/data/IHV-LoRaWAN Devices.xlsx"))

    assert not any(
        is_ignored_sensor_identity(
            device_name=record["inventory_name"],
            dev_eui=record["dev_eui"],
        )
        for record in records
    )


def test_inventory_owner_exposes_complete_load_and_merge_contracts() -> None:
    """Keep intermediate identity and row-overlay policy private to inventory enrichment."""
    assert inventory_owner.__all__ == ["load_inventory_records", "merge_rows_with_inventory"]
    for name in (
        "apply_inventory_record",
        "match_inventory_record",
        "unique_inventory_name_map",
    ):
        assert not hasattr(inventory_owner, name)
