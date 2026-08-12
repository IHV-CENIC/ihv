"""Regression tests for ThingsBoard dashboard probe helpers."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest

from dashboard.thingsboard import (
    thingsboard_auth,
    thingsboard_dashboards,
    thingsboard_entities,
    thingsboard_inventory,
    thingsboard_transport,
    thingsboard_variable_markdown,
    thingsboard_variable_summary,
    thingsboard_variables,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.thingsboard_test_support import patch_function_globals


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

    rendered = thingsboard_variable_markdown.render_markdown(inventory)

    assert "# ThingsBoard Variables" in rendered
    assert "- Entity aliases: `Soil Alias`" in rendered
    assert "- Widget titles: `Overview`" in rendered
    assert "- Target dashboard IDs: `Water Sensors` (`dash-2`)" in rendered
    assert (
        "- `Soil Alias`: filter=`singleEntity`, entity_type=`DEVICE`, entity_id=`device-1`"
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

    canonical_summary = thingsboard_variable_summary.summarize_dashboard(
        {
            "title": "Sensors Map",
            "configuration": {
                "entityAliases": alias_payload,
                "widgets": [{"entityAliasId": "alias-1"}],
            },
        }
    )
    name_only_summary = thingsboard_variable_summary.summarize_dashboard(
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


def test_thingsboard_clients_keep_direct_ownership_boundaries() -> None:
    """Keep session, dashboard-endpoint, and inventory-report surfaces independently owned."""

    for name in (
        "ThingsBoardSession",
        "api_request",
        "dashboard_id_from_item",
        "fetch_dashboard",
        "fetch_dashboards",
        "fetch_all_dashboards",
        "load_authenticated_session",
        "session_request",
    ):
        assert name not in thingsboard_inventory.__dict__
    assert set(thingsboard_inventory.__all__) == {"collect_inventory", "print_summary"}

    assert find_spec("dashboard.thingsboard.thingsboard_api") is None
    for name in ("ThingsBoardSession", "api_request", "session_request"):
        assert name not in thingsboard_auth.__dict__
    assert set(thingsboard_auth.__all__) == {
        "fetch_current_user",
        "load_authenticated_session",
        "login_headers",
    }
    for name in ("Request", "dataclass", "urlopen"):
        assert name not in thingsboard_transport.__dict__
    assert set(thingsboard_transport.__all__) == {
        "ThingsBoardSession",
        "api_request",
        "session_request",
    }
    assert thingsboard_entities.__all__ == ["entity_id_from_value"]
    assert "api_request" not in thingsboard_dashboards.__dict__
    assert set(thingsboard_dashboards.__all__) == {
        "dashboard_id_from_item",
        "fetch_dashboard",
        "fetch_dashboards",
        "fetch_all_dashboards",
        "find_dashboard_id_by_title",
        "save_dashboard",
    }


def test_thingsboard_entity_ids_accept_only_nonempty_flat_or_nested_ids() -> None:
    """Normalize the two ThingsBoard entity-ID shapes without coercing invalid values."""

    assert thingsboard_entities.entity_id_from_value("device-1") == "device-1"
    assert thingsboard_entities.entity_id_from_value({"id": "device-2"}) == "device-2"
    assert thingsboard_entities.entity_id_from_value({"id": ""}) is None
    assert thingsboard_entities.entity_id_from_value(42) is None


def test_thingsboard_auth_login_headers_uses_the_shared_rest_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build JWT headers through the session client's single JSON-request owner."""

    calls: list[dict[str, object]] = []

    def fake_api_request(**kwargs: object) -> dict[str, object]:
        """Capture the login request and return a minimal JWT payload."""

        calls.append(dict(kwargs))
        return {"token": "access-token", "refreshToken": "refresh-token"}

    patch_function_globals(
        monkeypatch,
        thingsboard_auth.login_headers,
        {"_api_request": fake_api_request},
    )

    headers, auth_mode, has_refresh_token = thingsboard_auth.login_headers(
        base_url="https://thingsboard.example.invalid",
        config={"auth": {"username": "operator", "password": "secret"}},
        ssl_context=None,
    )

    assert headers == {"X-Authorization": "Bearer access-token"}
    assert auth_mode == "jwt-login"
    assert has_refresh_token is True
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "path": "/api/auth/login",
            "method": "POST",
            "headers": {},
            "ssl_context": None,
            "payload": {"username": "operator", "password": "secret"},
        }
    ]


def test_thingsboard_session_request_uses_the_shared_rest_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bind authenticated connection details once before issuing a request."""

    calls: list[dict[str, object]] = []

    def fake_api_request(**kwargs: object) -> dict[str, object]:
        """Capture the low-level request and return an empty JSON object."""
        calls.append(dict(kwargs))
        return {}

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_request,
        {"api_request": fake_api_request},
    )

    assert (
        thingsboard_transport.session_request(session, path="/api/dashboard", method="GET")
        == {}
    )
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "path": "/api/dashboard",
            "method": "GET",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "payload": None,
        }
    ]


def test_thingsboard_dashboard_client_uses_the_typed_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fetch dashboard pages through the direct dashboard-read client."""

    calls: list[dict[str, object]] = []

    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, object]:
        """Capture the dashboard request and return one empty result page."""

        calls.append((session, dict(kwargs)))
        return {"data": [], "hasNext": False}

    patch_function_globals(
        monkeypatch,
        thingsboard_dashboards.fetch_dashboards,
        {"_session_request": fake_session_request},
    )

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    payload = thingsboard_dashboards.fetch_dashboards(
        session,
        page_size=25,
        page=2,
    )

    assert payload == {"data": [], "hasNext": False}
    assert calls == [
        (
            session,
            {
                "path": "/api/tenant/dashboards?pageSize=25&page=2",
                "method": "GET",
            },
        )
    ]


def test_thingsboard_dashboard_client_collects_all_tenant_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep full dashboard traversal in the direct dashboard-read client."""
    calls: list[tuple[ThingsBoardSession, int, int]] = []

    def fake_fetch_dashboards(
        session: ThingsBoardSession,
        *,
        page_size: int,
        page: int,
    ) -> dict[str, object]:
        """Return two staged dashboard pages while recording their request coordinates."""
        calls.append((session, page_size, page))
        if page == 0:
            return {
                "data": [
                    {"title": "Sensors Map", "id": {"id": "dash-1"}},
                ],
                "hasNext": True,
            }
        return {
            "data": [
                {"title": "Water Sensors", "id": {"id": "dash-2"}},
            ],
            "hasNext": False,
        }

    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    patch_function_globals(
        monkeypatch,
        thingsboard_dashboards.fetch_all_dashboards,
        {"fetch_dashboards": fake_fetch_dashboards},
    )

    dashboards = thingsboard_dashboards.fetch_all_dashboards(session, page_size=1)

    assert dashboards == [
        {"title": "Sensors Map", "id": {"id": "dash-1"}},
        {"title": "Water Sensors", "id": {"id": "dash-2"}},
    ]
    assert calls == [(session, 1, 0), (session, 1, 1)]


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

    def fake_dashboard_id_from_item(item: dict[str, object]) -> str | None:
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
            "_dashboard_id_from_item": fake_dashboard_id_from_item,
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
