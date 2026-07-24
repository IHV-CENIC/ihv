"""Regression tests for the direct ThingsBoard device-inventory runtime."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard import thingsboard_device_inventory
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from tests.thingsboard_test_support import patch_function_globals


def test_collect_telemetry_inventory_keeps_device_and_global_keys_stable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collect device details and a sorted global telemetry-key union from one session."""

    def fake_load_device_inventory_session(
        config_path: Path,
        page_size: int,
    ) -> thingsboard_device_inventory.DeviceInventorySession:
        """Return one session and two representative ThingsBoard device-info records."""

        assert config_path == Path("dashboard/thingsboard-credentials.secret.yaml")
        assert page_size == 50
        return thingsboard_device_inventory.DeviceInventorySession(
            session=ThingsBoardSession(
                base_url="https://thingsboard.example.test",
                ssl_context=None,
                headers={"X-Authorization": "Bearer test"},
                auth_mode="access-token",
                has_refresh_token=False,
            ),
            device_infos=[
                {"id": {"id": "device-1"}, "name": "SE01-LS-1", "type": "default"},
                {"id": {"id": "device-2"}, "name": "EM300-DI", "type": "pulse"},
            ],
        )

    def fake_fetch_timeseries_keys(
        session: ThingsBoardSession,
        *,
        device_id: str,
    ) -> list[str]:
        """Return a deterministic telemetry-key list for each requested device."""

        assert session.base_url == "https://thingsboard.example.test"
        return (
            ["humidity", "temperature"]
            if device_id == "device-1"
            else ["pulse", "temperature"]
        )

    patch_function_globals(
        monkeypatch,
        thingsboard_device_inventory.collect_telemetry_inventory,
        {
            "fetch_timeseries_keys": fake_fetch_timeseries_keys,
            "load_device_inventory_session": fake_load_device_inventory_session,
        },
    )

    inventory = thingsboard_device_inventory.collect_telemetry_inventory(
        Path("dashboard/thingsboard-credentials.secret.yaml"),
        50,
    )

    assert inventory == {
        "auth_mode": "access-token",
        "base_url": "https://thingsboard.example.test",
        "device_count": 2,
        "devices": [
            {
                "id": "device-1",
                "name": "SE01-LS-1",
                "timeseries_keys": ["humidity", "temperature"],
                "type": "default",
            },
            {
                "id": "device-2",
                "name": "EM300-DI",
                "timeseries_keys": ["pulse", "temperature"],
                "type": "pulse",
            },
        ],
        "global_timeseries_keys": ["humidity", "pulse", "temperature"],
        "has_refresh_token": False,
    }


def test_device_inventory_runtime_exposes_the_documented_public_surface() -> None:
    """Keep device consumers on explicit runtime functions instead of the CLI module."""

    assert set(thingsboard_device_inventory.__all__) == {
        "DeviceAttributeRecord",
        "DeviceInventorySession",
        "collect_telemetry_inventory",
        "device_id",
        "device_name",
        "fetch_device_attributes",
        "fetch_device_infos",
        "fetch_timeseries_keys",
        "load_device_attribute_records",
        "load_device_inventory_session",
    }
    assert not {"DeviceInfoSession", "load_device_info_session"}.intersection(
        thingsboard_device_inventory.__dict__
    )
