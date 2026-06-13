"""Regression tests for ThingsBoard dashboard probe helpers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from dashboard_probe_test_support import (
    collect_thingsboard_access_inventory,
    collect_thingsboard_inventory,
    inventory_fetch_dashboards,
    render_thingsboard_markdown,
    summarize_thingsboard_dashboard,
)


def test_render_thingsboard_markdown_includes_aliases_and_target_titles() -> None:
    """Render linked dashboard titles and alias details for review-friendly output."""
    inventory = {
        "base_url": "https://thingsboard.example.invalid",
        "auth_mode": "token",
        "dashboard_count": 2,
        "global_values": {
            "aliases": ["Soil Alias"],
            "timeseries": ["data_temp"],
            "attributes": ["latitude"],
            "functions": ["calc"],
        },
        "dashboards": [
            {
                "title": "Sensors Map",
                "id": "dash-1",
                "toolbar": {"showTitle": True},
                "aliases": [
                    {
                        "id": "alias-1",
                        "alias": "Soil Alias",
                        "filter_type": "singleEntity",
                        "entity_type": "DEVICE",
                        "entity_id": "device-1",
                    }
                ],
                "filters": ["block"],
                "referenced_aliases": ["Soil Alias"],
                "data_keys": {
                    "timeseries": ["data_temp"],
                    "attributes": ["latitude"],
                    "functions": ["calc"],
                },
                "widget_titles": ["Overview"],
                "target_dashboard_ids": ["dash-2"],
            },
            {
                "title": "Water Sensors",
                "id": "dash-2",
                "toolbar": {},
                "aliases": [],
                "filters": [],
                "referenced_aliases": [],
                "data_keys": {"timeseries": [], "attributes": [], "functions": []},
                "widget_titles": [],
                "target_dashboard_ids": [],
            },
        ],
    }

    rendered = render_thingsboard_markdown(inventory)

    assert "# ThingsBoard Variables" in rendered
    assert "- Entity aliases: `Soil Alias`" in rendered
    assert "- Widget titles: `Overview`" in rendered
    assert "- Target dashboard IDs: `Water Sensors` (`dash-2`)" in rendered
    assert (
        "- `Soil Alias`: filter=`singleEntity`, entity_type=`DEVICE`, "
        "entity_id=`device-1`"
    ) in rendered


def test_thingsboard_summary_requires_canonical_title_and_alias_fields() -> None:
    """Ignore removed ThingsBoard dashboard field aliases when summarizing inventory."""
    alias_payload = {
        "alias-1": {
            "alias": "Soil Alias",
            "filter": {
                "type": "singleEntity",
                "singleEntity": {"entityType": "DEVICE", "id": "device-1"},
            },
        }
    }

    canonical_summary = summarize_thingsboard_dashboard(
        {
            "title": "Sensors Map",
            "configuration": {
                "entityAliases": alias_payload,
                "widgets": [{"entityAliasId": "alias-1"}],
            },
        }
    )
    name_only_summary = summarize_thingsboard_dashboard(
        {
            "name": "Name Only Sensors Map",
            "configuration": {
                "entityAliases": alias_payload,
                "widgets": [{"dsEntityAliasId": "alias-1"}],
            },
        }
    )

    assert canonical_summary["title"] == "Sensors Map"
    assert canonical_summary["referenced_aliases"] == ["Soil Alias"]
    assert name_only_summary["title"] is None
    assert name_only_summary["referenced_aliases"] == []


def test_thingsboard_variables_collect_inventory_uses_shared_dashboard_page_helper() -> None:
    """Keep the variables probe on the shared ThingsBoard dashboard-page fetch contract."""
    globals_dict = collect_thingsboard_inventory.__globals__
    calls: list[dict[str, object]] = []

    def fake_shared_fetch_dashboards(**kwargs: object) -> dict[str, object]:
        """Stub ThingsBoard dashboard list fetch that records calls."""
        calls.append(dict(kwargs))
        return {
            "data": [
                {
                    "id": {"id": "dash-1"},
                    "title": "Sensors Map",
                }
            ]
        }

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return SimpleNamespace(
            base_url="https://thingsboard.example.invalid",
            headers={"X-Authorization": "Bearer test"},
            ssl_context=None,
            auth_mode="token",
            has_refresh_token=False,
        )

    def fake_dashboard_id_from_item(item: dict[str, object]) -> str | None:
        """Stub dashboard ID extractor that reads nested or flat IDs."""
        identifier = item.get("id")
        if not isinstance(identifier, dict):
            return None
        value = identifier.get("id")
        return value if isinstance(value, str) else None

    def fake_fetch_dashboard(**kwargs: object) -> dict[str, object]:
        """Stub single-dashboard fetch returning a minimal dashboard payload."""
        return {
            "id": {"id": kwargs["dashboard_id"]},
            "title": "Sensors Map",
            "configuration": {
                "entityAliases": {},
                "filters": {},
                "widgets": {},
            },
        }

    original_shared_fetch_dashboards = globals_dict["shared_fetch_dashboards"]
    original_dashboard_id_from_item = globals_dict["dashboard_id_from_item"]
    original_load_authenticated_session = globals_dict["load_authenticated_session"]
    original_fetch_dashboard = globals_dict["fetch_dashboard"]

    try:
        globals_dict["shared_fetch_dashboards"] = fake_shared_fetch_dashboards
        globals_dict["dashboard_id_from_item"] = fake_dashboard_id_from_item
        globals_dict["load_authenticated_session"] = fake_load_authenticated_session
        globals_dict["fetch_dashboard"] = fake_fetch_dashboard

        inventory = collect_thingsboard_inventory(Path("dashboard/credentials.yaml"), 25)
    finally:
        globals_dict["shared_fetch_dashboards"] = original_shared_fetch_dashboards
        globals_dict["dashboard_id_from_item"] = original_dashboard_id_from_item
        globals_dict["load_authenticated_session"] = original_load_authenticated_session
        globals_dict["fetch_dashboard"] = original_fetch_dashboard

    assert inventory_fetch_dashboards is globals_dict["shared_fetch_dashboards"]
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "page_size": 25,
        }
    ]
    assert inventory["dashboard_count"] == 1
    assert inventory["auth_mode"] == "token"


def test_thingsboard_inventory_collect_inventory_normalizes_entity_ids() -> None:
    """Keep the inventory probe on one shared nested-or-flat ThingsBoard ID contract."""
    globals_dict = collect_thingsboard_access_inventory.__globals__

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return SimpleNamespace(
            base_url="https://thingsboard.example.invalid",
            headers={"X-Authorization": "Bearer test"},
            ssl_context=None,
            auth_mode="token",
            has_refresh_token=False,
        )

    def fake_fetch_current_user(**_kwargs: object) -> dict[str, object]:
        """Stub current-user fetch returning a tenant admin payload."""
        return {
            "email": "operator@example.invalid",
            "authority": "TENANT_ADMIN",
            "tenantId": {"id": "tenant-1"},
            "customerId": "customer-1",
        }

    def fake_fetch_dashboards(**_kwargs: object) -> dict[str, object]:
        """Stub dashboard list fetch returning two sample dashboards."""
        return {
            "data": [
                {"title": "Sensors Map", "id": {"id": "dash-1"}},
                {"title": "Water Sensors", "id": "dash-2"},
            ]
        }

    original_load_authenticated_session = globals_dict["load_authenticated_session"]
    original_fetch_current_user = globals_dict["fetch_current_user"]
    original_fetch_dashboards = globals_dict["fetch_dashboards"]

    try:
        globals_dict["load_authenticated_session"] = fake_load_authenticated_session
        globals_dict["fetch_current_user"] = fake_fetch_current_user
        globals_dict["fetch_dashboards"] = fake_fetch_dashboards

        inventory = collect_thingsboard_access_inventory(
            Path("dashboard/credentials.yaml"),
            25,
        )
    finally:
        globals_dict["load_authenticated_session"] = original_load_authenticated_session
        globals_dict["fetch_current_user"] = original_fetch_current_user
        globals_dict["fetch_dashboards"] = original_fetch_dashboards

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
