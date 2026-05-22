from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "tmp" / "generate_device_block_map.py")
)

normalize_block = SCRIPT_GLOBALS["normalize_block"]
normalize_eui_hint = SCRIPT_GLOBALS["normalize_eui_hint"]
resolve_entry = SCRIPT_GLOBALS["resolve_entry"]


def test_normalize_helpers_trim_values() -> None:
    assert normalize_block("  B   North ") == "B North"
    assert normalize_eui_hint(" dd933 ") == "dd933"
    assert normalize_eui_hint("not seen") is None


def test_resolve_entry_matches_exact_device_name() -> None:
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "EM500-CO2-915M-1",
            "Block": "P",
            "Description": "CO2 sensor",
            "Match with EUI": "",
        },
        devices_by_name={
            "EM500-CO2-915M-1": {
                "device_name": "EM500-CO2-915M-1",
                "dev_eui": "24e124126f015410",
                "application_name": "EM500-CO2-915M",
            }
        },
        devices_by_dev_eui={
            "24e124126f015410": {
                "device_name": "EM500-CO2-915M-1",
                "dev_eui": "24e124126f015410",
                "application_name": "EM500-CO2-915M",
            }
        },
    )

    assert unresolved is None
    assert resolved is not None
    assert resolved["device_name"] == "EM500-CO2-915M-1"
    assert resolved["dev_eui"] == "24e124126f015410"
    assert resolved["block"] == "P"
    assert resolved["resolution"] == "exact-device-name"


def test_resolve_entry_matches_dev_eui_suffix() -> None:
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "SE01-LS-dd933",
            "Block": "F ",
            "Description": "Field environmental sensor",
            "Match with EUI": "dd933",
        },
        devices_by_name={},
        devices_by_dev_eui={
            "a840412f365dd933": {
                "device_name": "SE01-LS-4",
                "dev_eui": "a840412f365dd933",
                "application_name": "SE01-LS-4",
            }
        },
    )

    assert unresolved is None
    assert resolved is not None
    assert resolved["device_name"] == "SE01-LS-4"
    assert resolved["gis_device_name"] == "SE01-LS-dd933"
    assert resolved["block"] == "F"
    assert resolved["resolution"] == "dev-eui-suffix"


def test_resolve_entry_reports_unresolved_placeholder() -> None:
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "SDI-12-LS-US915-###",
            "Block": "",
            "Description": "Placeholder row",
            "Match with EUI": "not seen",
        },
        devices_by_name={},
        devices_by_dev_eui={},
    )

    assert resolved is None
    assert unresolved is not None
    assert unresolved["gis_device_name"] == "SDI-12-LS-US915-###"
    assert unresolved["block"] is None
    assert unresolved["match_with_eui"] is None