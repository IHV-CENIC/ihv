"""Regression tests for the generated device-to-block mapping helper."""

from __future__ import annotations

import csv
import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "tmp" / "generate_device_block_map.py"))

normalize_block = SCRIPT_GLOBALS["normalize_block"]
normalize_eui_hint = SCRIPT_GLOBALS["normalize_eui_hint"]
parse_canonical_coordinates = SCRIPT_GLOBALS["parse_canonical_coordinates"]
collect_mapping = SCRIPT_GLOBALS["collect_mapping"]
resolve_entry = SCRIPT_GLOBALS["resolve_entry"]
select_preferred_device_record = SCRIPT_GLOBALS["select_preferred_device_record"]


def test_normalize_helpers_trim_values() -> None:
    """Normalize block and EUI hint values while collapsing placeholders."""
    assert normalize_block("  B   North ") == "B North"
    assert normalize_block("-") is None
    assert normalize_eui_hint(" dd933 ") == "dd933"
    assert normalize_eui_hint("not seen") is None


def test_parse_canonical_coordinates_reads_first_coordinate_pair() -> None:
    """Extract the first latitude/longitude pair from a mixed sensor string."""
    assert parse_canonical_coordinates(
        "Sensor A: lat=38.46017148, lon=-122.890502608 | Sensor B: lat=38.1, lon=-122.2"
    ) == (38.46017148, -122.890502608)


def test_resolve_entry_matches_exact_device_name() -> None:
    """Prefer an exact live-device name match when resolving one GIS sensor row."""
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "EM500-CO2-915M-1",
            "Block": "P",
            "Label": "CO₂ Sensor - P",
            "Description": "CO2 sensor",
            "Slope": "upslope",
            "euid": "",
            "kmz coords": "lat=38.1, lon=-122.2",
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
    assert resolved["label"] == "CO₂ Sensor - P"
    assert resolved["slope"] == "upslope"
    assert resolved["latitude"] == 38.1
    assert resolved["longitude"] == -122.2
    assert resolved["resolution"] == "exact-device-name"


def test_resolve_entry_matches_dev_eui_suffix() -> None:
    """Fall back to matching a GIS row by the live device's EUI suffix."""
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "SE01-LS-dd933",
            "Block": "F ",
            "Label": "Soil Sensor - F",
            "Description": "Field environmental sensor",
            "Slope": "upslope",
            "euid": "dd933",
            "kmz coords": "lat=38.2, lon=-122.3",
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
    assert resolved["label"] == "Soil Sensor - F"
    assert resolved["slope"] == "upslope"
    assert resolved["latitude"] == 38.2
    assert resolved["longitude"] == -122.3
    assert resolved["resolution"] == "dev-eui-suffix"


def test_select_preferred_device_record_prefers_parent_exact_match() -> None:
    """Prefer the parent exact-name record over a looser child-sensor match."""
    selected = select_preferred_device_record(
        [
            {
                "gis_device_name": "SE0X-LS-1 Sensor 4",
                "device_name": "SE0X-LS-1",
                "resolution": "dev-eui-suffix",
                "latitude": 38.462168288,
                "longitude": -122.898497068,
            },
            {
                "gis_device_name": "SE0X-LS-1",
                "device_name": "SE0X-LS-1",
                "resolution": "exact-device-name",
                "latitude": 38.462145901,
                "longitude": -122.898487708,
            },
        ]
    )

    assert selected["gis_device_name"] == "SE0X-LS-1"
    assert selected["latitude"] == 38.462145901
    assert selected["longitude"] == -122.898487708


def test_resolve_entry_reports_unresolved_placeholder() -> None:
    """Return an unresolved placeholder record when no live device matches a GIS row."""
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "SDI-12-LS-US915-###",
            "Block": "",
            "Label": "",
            "Description": "Placeholder row",
            "Slope": "",
            "euid": "not seen",
        },
        devices_by_name={},
        devices_by_dev_eui={},
    )

    assert resolved is None
    assert unresolved is not None
    assert unresolved["gis_device_name"] == "SDI-12-LS-US915-###"
    assert unresolved["block"] is None
    assert unresolved["label"] is None
    assert unresolved["slope"] is None
    assert unresolved["eui_hint"] is None


def test_collect_mapping_omits_internal_matching_fields(monkeypatch, tmp_path: Path) -> None:
    """Drop internal matching-only fields from the exported mapping payload."""
    csv_path = tmp_path / "GIS" / "IHV Sensors.csv"
    csv_path.parent.mkdir(parents=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "Device Name",
                "Block",
                "Label",
                "Description",
                "Slope",
                "euid",
                "kmz coords",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Device Name": "EM500-CO2-915M-1",
                "Block": "P",
                "Label": "CO2 Sensor - P",
                "Description": "CO2 sensor",
                "Slope": "upslope",
                "euid": "",
                "kmz coords": "lat=38.1, lon=-122.2",
            }
        )
        writer.writerow(
            {
                "Device Name": "RAK12027 Earthquake Sensor",
                "Block": "-",
                "Label": "Earthquake Sensor",
                "Description": "Seismic sensor",
                "Slope": "-",
                "euid": "ac1f09fffe187239",
                "kmz coords": "",
            }
        )

    config_path = tmp_path / "dashboard" / "thingsboard-credentials.secret.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("url: https://example.invalid\n", encoding="utf-8")

    monkeypatch.setitem(collect_mapping.__globals__, "REPO_ROOT", tmp_path)
    monkeypatch.setitem(
        collect_mapping.__globals__,
        "load_live_devices",
        lambda _config_path, _page_size: [
            {
                "device_name": "EM500-CO2-915M-1",
                "dev_eui": "24e124126f015410",
                "application_name": "EM500-CO2-915M",
            }
        ],
    )

    payload = collect_mapping(csv_path=csv_path, config_path=config_path, page_size=100)

    by_device_name = payload["by_device_name"]["EM500-CO2-915M-1"]
    assert set(by_device_name) == {
        "dev_eui",
        "block",
        "label",
        "slope",
        "application_name",
        "latitude",
        "longitude",
    }

    by_dev_eui = payload["by_dev_eui"]["24e124126f015410"]
    assert set(by_dev_eui) == {
        "device_name",
        "block",
        "label",
        "slope",
        "application_name",
        "latitude",
        "longitude",
    }

    assert set(payload["by_block"]["P"][0]) == {
        "device_name",
        "dev_eui",
        "label",
        "slope",
        "latitude",
        "longitude",
    }

    assert set(payload["devices"][0]) == {
        "block",
        "label",
        "slope",
        "description",
        "eui_hint",
        "latitude",
        "longitude",
        "device_name",
        "dev_eui",
        "application_name",
    }

    assert payload["unresolved"] == [
        {
            "device_name": "RAK12027 Earthquake Sensor",
            "block": None,
            "label": "Earthquake Sensor",
            "slope": None,
            "description": "Seismic sensor",
            "eui_hint": "ac1f09fffe187239",
            "latitude": None,
            "longitude": None,
        }
    ]
