"""Regression tests for the ThingsBoard device-block sync helper."""

from __future__ import annotations

import pytest

from dashboard.thingsboard.thingsboard_device_block_sync_plan import (
    build_attribute_payload,
    build_attribute_delete_keys,
    build_device_entity_payload,
    collect_updates,
    STALE_SERVER_SCOPE_ATTRIBUTE_KEYS,
    MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS,
)
from dashboard.thingsboard.sync_thingsboard_device_blocks import select_devices_by_name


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
        "location_source": "GIS/IHV-2026-06-24.kmz",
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
    """Delete both stale removed keys and omitted managed keys when a row is absent."""
    delete_keys = build_attribute_delete_keys({})

    assert delete_keys == list(STALE_SERVER_SCOPE_ATTRIBUTE_KEYS) + list(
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
                "location_source": "GIS/IHV-2026-06-24.kmz",
            },
            "attribute_delete_keys": list(STALE_SERVER_SCOPE_ATTRIBUTE_KEYS),
        }
    ]


def test_select_devices_by_name_limits_a_live_write_to_requested_devices() -> None:
    """Allow a targeted metadata correction without writing every mapped device."""
    devices = [
        {"id": "device-1", "name": "SDI-12-LS-US915-2"},
        {"id": "device-2", "name": "SDI-12-LS-US915-3"},
        {"id": "device-3", "name": "SE01-LS-1"},
    ]

    assert select_devices_by_name(devices, ["SDI-12-LS-US915-3"]) == [
        {"id": "device-2", "name": "SDI-12-LS-US915-3"}
    ]


def test_select_devices_by_name_rejects_unknown_live_devices() -> None:
    """Fail closed when a targeted update does not name a current tenant device."""
    with pytest.raises(ValueError, match="not found: missing-device"):
        select_devices_by_name([], ["missing-device"])
