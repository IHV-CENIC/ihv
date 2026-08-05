"""Regression tests for the ThingsBoard device-block sync helper."""

from __future__ import annotations

import pytest

from dashboard.thingsboard import sync_thingsboard_device_blocks
from dashboard.thingsboard import thingsboard_device_block_sync_execution as sync_execution
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_device_block_sync_plan import (
    DeviceBlockUpdate,
    MANAGED_SERVER_SCOPE_ATTRIBUTE_KEYS,
    STALE_SERVER_SCOPE_ATTRIBUTE_KEYS,
    build_attribute_payload,
    build_attribute_delete_keys,
    collect_updates,
    select_devices_by_name,
)
from tests.thingsboard_test_support import patch_function_globals


def test_build_attribute_payload_uses_expected_keys() -> None:
    """Build the managed attribute payload with the normalized GIS-backed fields."""
    payload = build_attribute_payload(
        {
            "block": "B North",
            "gis_device_name": "SE01-LS-dd92b",
            "resolution": "dev-eui-suffix",
            "label": "Soil Sensor - B North",
            "slope": "upslope",
            "fix": "RTK",
            "latitude": 38.46250203,
            "longitude": -122.894459648,
            "altitude_asl_m": 33.617,
        }
    )

    assert payload == {
        "block": "B North",
        "slope": "upslope",
        "fix": "RTK",
        "latitude": 38.46250203,
        "longitude": -122.894459648,
        "location_source": "postgresql://gis.map_catalog_sensors",
        "altitude_asl_m": 33.617,
        "altitude_vertical_datum": "NAVD88",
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
                    "description": "Soil sensor",
                    "slope": "downslope",
                    "fix": "RTK",
                    "latitude": 38.459496464,
                    "longitude": -122.892227802,
                    "altitude_asl_m": 50.5,
                }
            },
            "by_dev_eui": {},
        },
        [
            {"id": "device-1", "name": "SE01-LS-1"},
            {"id": "device-2", "name": "EM300-DI"},
        ],
    )

    assert unmatched == ["EM300-DI"]
    assert updates == [
        DeviceBlockUpdate(
            device_id="device-1",
            device_name="SE01-LS-1",
            entity_label="Soil Sensor - Cc",
            entity_description="Soil sensor",
            attributes={
                "block": "Cc",
                "slope": "downslope",
                "fix": "RTK",
                "latitude": 38.459496464,
                "longitude": -122.892227802,
                "location_source": "postgresql://gis.map_catalog_sensors",
                "altitude_asl_m": 50.5,
                "altitude_vertical_datum": "NAVD88",
            },
            attribute_delete_keys=STALE_SERVER_SCOPE_ATTRIBUTE_KEYS,
        )
    ]


def test_collect_updates_falls_back_to_dev_eui_for_entity_name_aliases() -> None:
    """Map a ThingsBoard display alias through its immutable LoRaWAN identity."""

    updates, unmatched = collect_updates(
        {
            "by_device_name": {},
            "by_dev_eui": {
                "a8404117585fd05d": {
                    "device_name": "SDI-12-LS-US915-6",
                    "block": "I",
                    "label": "UV Sensor",
                    "description": "Apogee SU-221 UV Sensor",
                    "slope": None,
                    "fix": "RTK",
                    "latitude": 38.455323544,
                    "longitude": -122.899242712,
                    "altitude_asl_m": 62.264,
                }
            },
        },
        [
            {
                "id": "apogee-device-id",
                "name": "Legacy display alias",
                "dev_eui": "a8404117585fd05d",
            }
        ],
    )

    assert unmatched == []
    assert updates[0].device_name == "Legacy display alias"
    assert updates[0].entity_label == "UV Sensor"
    assert updates[0].entity_description == "Apogee SU-221 UV Sensor"
    assert updates[0].attributes == {
        "block": "I",
        "fix": "RTK",
        "latitude": 38.455323544,
        "longitude": -122.899242712,
        "location_source": "postgresql://gis.map_catalog_sensors",
        "altitude_asl_m": 62.264,
        "altitude_vertical_datum": "NAVD88",
    }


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


def test_device_block_sync_uses_the_authenticated_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep block-sync reads and writes on the typed session request boundary."""
    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, object] | None:
        """Record the request and provide the device entity needed for its label update."""
        calls.append((session, dict(kwargs)))
        if kwargs["path"] == "/api/device/device-1" and kwargs["method"] == "GET":
            return {
                "id": {"entityType": "DEVICE", "id": "device-1"},
                "name": "SE01-LS-1",
                "type": "default",
                "label": "",
                "version": 3,
            }
        return None

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    patch_function_globals(
        monkeypatch,
        sync_execution.apply_device_block_updates,
        {"_session_request": fake_session_request},
    )

    sync_execution.apply_device_block_updates(
        session,
        [
            DeviceBlockUpdate(
                device_id="device-1",
                device_name="SE01-LS-1",
                entity_label="Soil Sensor - Cc",
                entity_description="Soil sensor",
                attributes={"block": "Cc"},
                attribute_delete_keys=("block", "latitude"),
            )
        ],
    )

    assert calls == [
        (
            session,
            {
                "path": (
                    "/api/plugins/telemetry/DEVICE/device-1/SERVER_SCOPE?keys=block,latitude"
                ),
                "method": "DELETE",
            },
        ),
        (
            session,
            {
                "path": "/api/plugins/telemetry/DEVICE/device-1/attributes/SERVER_SCOPE",
                "method": "POST",
                "payload": {"block": "Cc"},
            },
        ),
        (session, {"path": "/api/device/device-1", "method": "GET"}),
        (
            session,
            {
                "path": "/api/device",
                "method": "POST",
                "payload": {
                    "id": {"entityType": "DEVICE", "id": "device-1"},
                    "name": "SE01-LS-1",
                    "type": "default",
                    "label": "Soil Sensor - Cc",
                    "additionalInfo": {"description": "Soil sensor"},
                    "version": 3,
                },
            },
        ),
    ]
    assert not hasattr(sync_thingsboard_device_blocks, "session_request")
    assert not hasattr(sync_thingsboard_device_blocks, "write_attributes")
    assert not hasattr(sync_thingsboard_device_blocks, "delete_attributes")
    assert not hasattr(sync_thingsboard_device_blocks, "write_device_entity_label")
