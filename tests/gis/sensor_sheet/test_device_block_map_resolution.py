"""Regression tests for device-block-map record resolution helpers."""

from __future__ import annotations

from gis.sensor_sheet.generate_device_block_map import _build_by_device_name
from gis.sensor_sheet.generate_device_block_map import _resolve_entry as resolve_entry


def test_resolve_entry_matches_exact_device_name() -> None:
    """Prefer an exact live-device name match when resolving one GIS sensor row."""
    resolved, unresolved = resolve_entry(
        {
            "Device Name": "EM500-CO2-915M-1",
            "Block": "P",
            "Label": "CO₂ Sensor - P",
            "Description": "CO2 sensor",
            "Slope": "upslope",
            "Fix": "RTK",
            "euid": "",
            "PostGIS coords": "lat=38.1, lon=-122.2",
            "Altitude ASL (m, NAVD88)": "50.5",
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
    assert resolved["fix"] == "RTK"
    assert resolved["altitude_asl_m"] == 50.5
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
            "PostGIS coords": "lat=38.2, lon=-122.3",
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
    selected = _build_by_device_name(
        [
            {
                "dev_eui": "abc",
                "block": "F",
                "application_name": "soil",
                "gis_device_name": "SE0X-LS-1 Sensor 4",
                "device_name": "SE0X-LS-1",
                "resolution": "dev-eui-suffix",
                "latitude": 38.462168288,
                "longitude": -122.898497068,
            },
            {
                "dev_eui": "abc",
                "block": "F",
                "application_name": "soil",
                "gis_device_name": "SE0X-LS-1",
                "device_name": "SE0X-LS-1",
                "resolution": "exact-device-name",
                "latitude": 38.462145901,
                "longitude": -122.898487708,
            },
        ]
    )

    selected = selected["SE0X-LS-1"]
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
    assert "eui_hint" not in unresolved


def test_resolve_entry_omits_other_location_devices() -> None:
    """Exclude other-location identities instead of reporting them as unresolved IHV rows."""

    for row in (
        {"Device Name": "RS485-LS-US915", "euid": ""},
        {"Device Name": "Renamed thermostat", "euid": "24e124715d483200"},
    ):
        resolved, unresolved = resolve_entry(
            row,
            devices_by_name={},
            devices_by_dev_eui={},
        )

        assert resolved is None
        assert unresolved is None
