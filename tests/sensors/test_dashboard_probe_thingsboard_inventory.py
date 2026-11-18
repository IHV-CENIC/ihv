"""ThingsBoard entity-ID normalization and inventory collection regressions."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from sensors.dashboard.thingsboard import thingsboard_dashboards
from sensors.thingsboard import (
    thingsboard_entities,
    thingsboard_inventory,
    thingsboard_variables,
)
from tests.support.thingsboard_test_support import patch_function_globals


def test_thingsboard_entity_ids_accept_only_nonempty_flat_or_nested_ids() -> None:
    """Normalize value and whole-item entity IDs without coercing invalid values."""

    assert thingsboard_entities.entity_id_from_value("device-1") == "device-1"
    assert thingsboard_entities.entity_id_from_value({"id": "device-2"}) == "device-2"
    assert thingsboard_entities.entity_id_from_value({"id": ""}) is None
    assert thingsboard_entities.entity_id_from_value(42) is None
    assert (
        thingsboard_entities.entity_id_from_item({"id": {"id": "dashboard-1"}})
        == "dashboard-1"
    )
    assert thingsboard_entities.entity_id_from_item({"name": "No ID"}) is None


def test_thingsboard_variables_collect_inventory_uses_full_dashboard_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the variables probe on the canonical full-dashboard fetch contract."""
    original_fetch_all_dashboards = thingsboard_variables.collect_inventory.__globals__[
        "_fetch_all_dashboards"
    ]
    calls: list[tuple[SimpleNamespace, int]] = []
    definition_calls: list[str] = []
    session = SimpleNamespace(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )

    def fake_fetch_all_dashboards(
        current_session: SimpleNamespace,
        *,
        page_size: int,
    ) -> list[dict[str, object]]:
        """Stub full dashboard fetch that records calls and returns two summaries."""
        calls.append((current_session, page_size))
        return [
            {"id": {"id": "dash-1"}, "title": "Sensors Map"},
            {"id": {"id": "dash-2"}, "title": "Water Sensors"},
        ]

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return session

    def fake_entity_id_from_item(item: dict[str, object]) -> str | None:
        """Stub dashboard ID extractor that reads nested or flat IDs."""
        identifier = item.get("id")
        if not isinstance(identifier, dict):
            return None
        value = identifier.get("id")
        return value if isinstance(value, str) else None

    def fake_fetch_dashboard(
        current_session: SimpleNamespace,
        *,
        dashboard_id: str,
    ) -> dict[str, object]:
        """Stub single-dashboard fetch returning a minimal dashboard payload."""
        assert current_session is session
        definition_calls.append(dashboard_id)
        return {
            "id": {"id": dashboard_id},
            "title": "Sensors Map",
            "configuration": {
                "entityAliases": {},
                "filters": {},
                "widgets": {},
            },
        }

    patch_function_globals(
        monkeypatch,
        thingsboard_variables.collect_inventory,
        {
            "_fetch_all_dashboards": fake_fetch_all_dashboards,
            "_entity_id_from_item": fake_entity_id_from_item,
            "_load_authenticated_session": fake_load_authenticated_session,
            "_fetch_dashboard": fake_fetch_dashboard,
        },
    )

    inventory = thingsboard_variables.collect_inventory(
        Path("dashboard/credentials.yaml"),
        25,
    )

    assert thingsboard_dashboards.fetch_all_dashboards is original_fetch_all_dashboards
    assert calls == [(session, 25)]
    assert definition_calls == ["dash-1", "dash-2"]
    assert inventory["dashboard_count"] == 2
    assert inventory["auth_mode"] == "token"


def test_thingsboard_inventory_collect_inventory_normalizes_entity_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the inventory probe on one shared nested-or-flat ThingsBoard ID contract."""

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return SimpleNamespace(
            base_url="https://thingsboard.example.invalid",
            headers={"X-Authorization": "Bearer test"},
            ssl_context=None,
            auth_mode="token",
            has_refresh_token=False,
        )

    def fake_fetch_current_user(_session: SimpleNamespace) -> dict[str, object]:
        """Stub current-user fetch returning a tenant admin payload."""
        return {
            "email": "operator@example.invalid",
            "authority": "TENANT_ADMIN",
            "tenantId": {"id": "tenant-1"},
            "customerId": "customer-1",
        }

    def fake_fetch_all_dashboards(
        _session: SimpleNamespace,
        *,
        page_size: int,
    ) -> list[dict[str, object]]:
        """Stub full dashboard fetch returning two sample dashboards."""
        assert page_size == 25
        return [
            {"title": "Sensors Map", "id": {"id": "dash-1"}},
            {"title": "Water Sensors", "id": "dash-2"},
        ]

    patch_function_globals(
        monkeypatch,
        thingsboard_inventory.collect_inventory,
        {
            "_load_authenticated_session": fake_load_authenticated_session,
            "_fetch_current_user": fake_fetch_current_user,
            "_fetch_all_dashboards": fake_fetch_all_dashboards,
        },
    )

    inventory = thingsboard_inventory.collect_inventory(
        Path("dashboard/credentials.yaml"),
        25,
    )

    assert inventory["current_user"] == {
        "email": "operator@example.invalid",
        "authority": "TENANT_ADMIN",
        "tenant_id": "tenant-1",
        "customer_id": "customer-1",
    }
    assert inventory["dashboards"] == {
        "count": 2,
        "items": [
            {"title": "Sensors Map", "id": "dash-1"},
            {"title": "Water Sensors", "id": "dash-2"},
        ],
    }
    assert inventory["has_refresh_token"] is False
