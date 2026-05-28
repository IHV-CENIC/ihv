"""Regression tests for the ThingsBoard device-block sync helper."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "tmp" / "sync_thingsboard_device_blocks.py"))

build_attribute_payload = SCRIPT_GLOBALS["build_attribute_payload"]
build_attribute_delete_keys = SCRIPT_GLOBALS["build_attribute_delete_keys"]
build_device_entity_payload = SCRIPT_GLOBALS["build_device_entity_payload"]
collect_updates = SCRIPT_GLOBALS["collect_updates"]
LEGACY_SERVER_SCOPE_ATTRIBUTE_KEYS = SCRIPT_GLOBALS["LEGACY_SERVER_SCOPE_ATTRIBUTE_KEYS"]
MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS = SCRIPT_GLOBALS[
    "MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS"
]


def test_build_attribute_payload_uses_expected_keys() -> None:
    """Build the managed attribute payload with the normalized GIS-backed fields."""
    payload = build_attribute_payload(
        {
            "block": "B North",
            "gis_device_name": "SE01-LS-dd92b",
            "resolution": "dev-eui-suffix",
            "label": "Soil Sensor - B North",
            "slope": "upslope",
            "latitude": 38.46250203,
            "longitude": -122.894459648,
        }
    )

    assert payload == {
        "block": "B North",
        "slope": "upslope",
        "latitude": 38.46250203,
        "longitude": -122.894459648,
        "lat": 38.46250203,
        "lon": -122.894459648,
        "location_source": "GIS/IHV.kmz",
    }


def test_build_device_entity_payload_sets_label_field() -> None:
    """Preserve the existing device entity fields while replacing the label."""
    payload = build_device_entity_payload(
        {
            "id": {"entityType": "DEVICE", "id": "device-1"},
            "name": "SE01-LS-1",
            "type": "default",
            "label": "",
            "version": 3,
        },
        "Soil Sensor - Cc",
    )

    assert payload == {
        "id": {"entityType": "DEVICE", "id": "device-1"},
        "name": "SE01-LS-1",
        "type": "default",
        "label": "Soil Sensor - Cc",
        "version": 3,
    }


def test_build_attribute_payload_omits_null_block() -> None:
    """Return an empty payload when no managed GIS attributes are present."""
    payload = build_attribute_payload(
        {
            "block": None,
            "label": None,
            "slope": None,
        }
    )

    assert payload == {}


def test_build_attribute_delete_keys_include_omitted_managed_keys() -> None:
    """Delete both legacy and managed keys when a mapping row is absent."""
    delete_keys = build_attribute_delete_keys({})

    assert delete_keys == list(LEGACY_SERVER_SCOPE_ATTRIBUTE_KEYS) + list(
        MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS
    )


def test_collect_updates_matches_mapped_devices_and_reports_unmatched() -> None:
    """Produce sync updates for matched devices and report the unmapped remainder."""
    updates, unmatched = collect_updates(
        {
            "by_device_name": {
                "SE01-LS-1": {
                    "block": "Cc",
                    "gis_device_name": "SE01-LS-1",
                    "resolution": "exact-device-name",
                    "label": "Soil Sensor - Cc",
                    "slope": "downslope",
                    "latitude": 38.459496464,
                    "longitude": -122.892227802,
                }
            }
        },
        [
            {"id": "device-1", "name": "SE01-LS-1"},
            {"id": "device-2", "name": "EM300-DI"},
        ],
    )

    assert unmatched == ["EM300-DI"]
    assert updates == [
        {
            "device_id": "device-1",
            "device_name": "SE01-LS-1",
            "entity_label": "Soil Sensor - Cc",
            "attributes": {
                "block": "Cc",
                "slope": "downslope",
                "latitude": 38.459496464,
                "longitude": -122.892227802,
                "lat": 38.459496464,
                "lon": -122.892227802,
                "location_source": "GIS/IHV.kmz",
            },
            "attribute_delete_keys": list(LEGACY_SERVER_SCOPE_ATTRIBUTE_KEYS),
        }
    ]
