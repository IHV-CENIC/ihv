"""Regression tests for direct ThingsBoard device query and inventory owners."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard import (
    thingsboard_device_attribute_records,
    thingsboard_device_queries,
    thingsboard_telemetry_inventory,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.thingsboard_test_support import patch_function_globals


def test_device_snapshot_indexes_projected_names_with_last_duplicate_winning() -> None:
    """Preserve the readers' previous device-name dictionary projection."""

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.test",
        ssl_context=None,
        headers={"X-Authorization": "Bearer test"},
        auth_mode="access-token",
        has_refresh_token=False,
    )
    duplicate = {"id": {"id": "device-2"}, "name": "EM500-CO2-915M-1"}
    snapshot = thingsboard_device_queries.DeviceSnapshot(
        session=session,
        device_infos=[
            {"id": {"id": "device-1"}, "name": "EM500-CO2-915M-1"},
            {"id": {"id": "device-unknown"}},
            duplicate,
        ],
    )

    assert snapshot.by_name == {
        "EM500-CO2-915M-1": duplicate,
        "unknown-device": {"id": {"id": "device-unknown"}},
    }


def test_collect_telemetry_inventory_keeps_device_and_global_keys_stable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collect device details and a sorted global telemetry-key union from one session."""

    def fake_load_device_snapshot(
        config_path: Path,
        page_size: int,
    ) -> thingsboard_device_queries.DeviceSnapshot:
        """Return one session and two representative ThingsBoard device-info records."""

        assert config_path == Path("dashboard/thingsboard-credentials.secret.yaml")
        assert page_size == 50
        return thingsboard_device_queries.DeviceSnapshot(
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
        thingsboard_telemetry_inventory.collect_telemetry_inventory,
        {
            "fetch_timeseries_keys": fake_fetch_timeseries_keys,
            "load_device_snapshot": fake_load_device_snapshot,
        },
    )

    inventory = thingsboard_telemetry_inventory.collect_telemetry_inventory(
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


def test_device_owners_expose_narrow_documented_public_surfaces() -> None:
    """Keep endpoint, attribute-record, and report consumers on distinct direct owners."""

    assert set(thingsboard_device_queries.__all__) == {
        "DeviceSnapshot",
        "device_id",
        "device_name",
        "fetch_device_attributes",
        "fetch_device_infos",
        "load_device_snapshot",
    }
    for moved_name in ("fetch_latest_timeseries_values", "fetch_timeseries_keys"):
        assert not hasattr(thingsboard_device_queries, moved_name)
    assert set(thingsboard_device_attribute_records.__all__) == {
        "DeviceAttributeRecord",
        "load_device_attribute_records",
    }
    assert thingsboard_telemetry_inventory.__all__ == ["collect_telemetry_inventory"]
    assert not (
        Path(__file__).parents[1]
        / "dashboard"
        / "thingsboard"
        / "thingsboard_device_inventory.py"
    ).exists()


def test_device_queries_use_the_authenticated_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep every inventory read on the typed session boundary and preserve API paths."""
    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> object:
        """Capture each request and return representative endpoint payloads."""
        calls.append((session, dict(kwargs)))
        path = kwargs["path"]
        if path == "/api/tenant/deviceInfos?pageSize=25&page=0":
            return {"data": [{"id": {"id": "device-1"}}], "hasNext": True}
        if path == "/api/tenant/deviceInfos?pageSize=25&page=1":
            return {"data": [{"id": {"id": "device-2"}}], "hasNext": False}
        if path == (
            "/api/plugins/telemetry/DEVICE/device-1/values/attributes?"
            "keys=device_name,latitude"
        ):
            return [
                {"key": "device_name", "value": "SE01-LS-1"},
                {"key": "latitude", "value": 38.46},
                {"key": None, "value": "ignored"},
            ]
        raise AssertionError(f"unexpected ThingsBoard path: {path}")

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    patch_function_globals(
        monkeypatch,
        thingsboard_device_queries.fetch_device_infos,
        {
            "_session_list_request": fake_session_request,
            "_session_object_request": fake_session_request,
        },
    )

    assert thingsboard_device_queries.fetch_device_infos(session, page_size=25) == [
        {"id": {"id": "device-1"}},
        {"id": {"id": "device-2"}},
    ]
    assert thingsboard_device_queries.fetch_device_attributes(
        session,
        current_device_id="device-1",
        keys=("device_name", "latitude"),
    ) == {"device_name": "SE01-LS-1", "latitude": 38.46}
    assert calls == [
        (
            session,
            {
                "path": "/api/tenant/deviceInfos?pageSize=25&page=0",
                "method": "GET",
                "error_message": (
                    "ThingsBoard device info list did not return a page payload"
                ),
            },
        ),
        (
            session,
            {
                "path": "/api/tenant/deviceInfos?pageSize=25&page=1",
                "method": "GET",
                "error_message": (
                    "ThingsBoard device info list did not return a page payload"
                ),
            },
        ),
        (
            session,
            {
                "path": (
                    "/api/plugins/telemetry/DEVICE/device-1/values/attributes?"
                    "keys=device_name,latitude"
                ),
                "method": "GET",
                "error_message": (
                    "ThingsBoard attribute values for device device-1 did not return a list"
                ),
            },
        ),
    ]
