"""Regression tests for the sensor-sheet inventory enrichment helpers."""

from __future__ import annotations

from pathlib import Path

from GIS.scripts import (
    enrich_sensor_sheet_inventory_matching,
    enrich_sensor_sheet_inventory_rows,
)
from GIS.scripts.enrich_sensor_sheet_inventory import load_inventory_records
from GIS.scripts.enrich_sensor_sheet_inventory_matching import (
    inventory_record_by_eui,
    match_inventory_record,
    unique_inventory_name_map,
)
from GIS.scripts.enrich_sensor_sheet_inventory_rows import (
    apply_inventory_record,
    merge_rows_with_inventory,
)
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity


REPO_ROOT = Path(__file__).resolve().parents[1]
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
            "inventory_name": "EM300-DI-US915 Pulse Counter",
            "base_name": "EM300-DI-US915 Pulse Counter",
            "serial_number": "6136F2067622430",
            "dev_eui": "24e124136f206762",
            "description": "Milesight EM300-DI dry-contact / pulse-counter sensor (LoRaWAN).",
            "family_key": "EM300-DI-US915 Pulse Counter",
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
    assert merged[2]["Device Name"] == "EM300-DI-US915 Pulse Counter"
    assert merged[2]["euid"] == "24e124136f206762"


def test_other_location_devices_are_excluded_by_name_and_immutable_eui() -> None:
    """Keep both known other-location devices out even when a live name changes."""

    assert is_ignored_sensor_identity(device_name="RS485-LS-US915")
    assert is_ignored_sensor_identity(device_name=" WT201-915M ")
    assert is_ignored_sensor_identity(dev_eui="A84041E1AD5C46F8")
    assert is_ignored_sensor_identity(dev_eui="24-E1-24-71-5D-48-32-00")
    assert not is_ignored_sensor_identity(
        device_name="SE01-LS-1",
        dev_eui="a8404166ab5c5efb",
    )


def test_checked_in_inventory_loader_omits_other_location_devices() -> None:
    """Preserve source workbook rows while omitting them from operational enrichment."""

    records = load_inventory_records(Path("GIS/IHV-LoRaWAN devices.xlsx"))

    assert not any(
        is_ignored_sensor_identity(
            device_name=record["inventory_name"],
            dev_eui=record["dev_eui"],
        )
        for record in records
    )


def test_inventory_row_owner_is_direct_without_matcher_forwarding() -> None:
    """Keep row overlay and merge APIs off the identity-matching surface."""
    command_source = ENRICHMENT_COMMAND.read_text(encoding="utf-8")

    assert enrich_sensor_sheet_inventory_matching.__all__ == [
        "inventory_name_candidates",
        "inventory_record_by_eui",
        "match_inventory_record",
        "match_inventory_record_by_eui_hint",
        "match_inventory_record_by_placeholder_family",
        "unique_inventory_match",
        "unique_inventory_name_map",
    ]
    assert enrich_sensor_sheet_inventory_rows.__all__ == [
        "apply_inventory_record",
        "build_missing_inventory_row",
        "merge_rows_with_inventory",
    ]
    assert not set(enrich_sensor_sheet_inventory_rows.__all__).intersection(
        enrich_sensor_sheet_inventory_matching.__dict__
    )
    assert "_matching_owner.match_inventory_record" in Path(
        enrich_sensor_sheet_inventory_rows.__file__
    ).read_text(encoding="utf-8")
    assert (
        "enrich_sensor_sheet_inventory_rows import merge_rows_with_inventory" in command_source
    )
