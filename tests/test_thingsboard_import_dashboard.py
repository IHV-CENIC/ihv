"""Tests for the promoted ThingsBoard dashboard import helper."""

from __future__ import annotations

import runpy
from pathlib import Path
from types import SimpleNamespace


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "thingsboard_import_dashboard.py")
)

find_dashboard_id_in_page = SCRIPT_GLOBALS["find_dashboard_id_in_page"]
find_dashboard_id_by_title = SCRIPT_GLOBALS["find_dashboard_id_by_title"]
import_dashboard = SCRIPT_GLOBALS["import_dashboard"]
main = SCRIPT_GLOBALS["main"]
prepare_dashboard_payload = SCRIPT_GLOBALS["prepare_dashboard_payload"]


def test_find_dashboard_id_in_page_matches_exact_title() -> None:
    """Return only the dashboard ID whose title matches exactly."""
    items = [
        {"title": "Device Health", "id": {"entityType": "DASHBOARD", "id": "dash-1"}},
        {
            "title": "Soil Sensors by Block",
            "id": {"entityType": "DASHBOARD", "id": "dash-2"},
        },
    ]

    assert find_dashboard_id_in_page(items, "Soil Sensors by Block") == "dash-2"
    assert find_dashboard_id_in_page(items, "Missing") is None


def test_find_dashboard_id_by_title_uses_shared_paged_loader() -> None:
    """Page through dashboard summaries via the shared ThingsBoard dashboard loader."""
    globals_dict = find_dashboard_id_by_title.__globals__
    calls: list[dict[str, object]] = []

    def fake_shared_fetch_dashboards(**kwargs: object) -> dict[str, object]:
        """Stub paginated dashboard list fetch that records calls and returns staged pages."""
        calls.append(dict(kwargs))
        if kwargs["page"] == 0:
            return {
                "data": [
                    {"title": "Device Health", "id": {"id": "dash-1"}},
                ],
                "hasNext": True,
            }
        return {
            "data": [
                {"title": "Soil Sensors by Block", "id": {"id": "dash-2"}},
            ],
            "hasNext": False,
        }

    original_shared_fetch_dashboards = globals_dict["shared_fetch_dashboards"]

    try:
        globals_dict["shared_fetch_dashboards"] = fake_shared_fetch_dashboards
        dashboard_id = find_dashboard_id_by_title(
            base_url="https://thingsboard.example.invalid",
            headers={"X-Authorization": "Bearer test"},
            ssl_context=None,
            title="Soil Sensors by Block",
            page_size=1,
        )
    finally:
        globals_dict["shared_fetch_dashboards"] = original_shared_fetch_dashboards

    assert dashboard_id == "dash-2"
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "page_size": 1,
            "page": 0,
        },
        {
            "base_url": "https://thingsboard.example.invalid",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "page_size": 1,
            "page": 1,
        },
    ]


def test_prepare_dashboard_payload_strips_server_fields_for_create() -> None:
    """Drop server-managed fields when preparing a create payload."""
    payload = {
        "title": "Soil Sensors by Block",
        "name": "Soil Sensors by Block",
        "id": {"entityType": "DASHBOARD", "id": "old-id"},
        "createdTime": 123,
        "tenantId": {"entityType": "TENANT", "id": "tenant"},
        "customerId": None,
        "assignedCustomers": [{"id": "customer"}],
        "configuration": {"widgets": {}},
    }

    prepared = prepare_dashboard_payload(payload, existing_dashboard=None)

    assert prepared["title"] == "Soil Sensors by Block"
    assert prepared["name"] == "Soil Sensors by Block"
    assert prepared["configuration"] == {"widgets": {}}
    assert "id" not in prepared
    assert "createdTime" not in prepared
    assert "tenantId" not in prepared
    assert "customerId" not in prepared
    assert "assignedCustomers" not in prepared


def test_prepare_dashboard_payload_merges_repo_fields_onto_existing_dashboard() -> None:
    """Preserve server-owned fields while overwriting repo-managed dashboard content."""
    payload = {
        "title": "Soil Sensors by Block",
        "name": "Soil Sensors by Block",
        "mobileHide": False,
        "configuration": {"widgets": {"new": {}}},
    }
    existing = {
        "id": {"entityType": "DASHBOARD", "id": "existing-id"},
        "title": "Old title",
        "name": "Old title",
        "createdTime": 123,
        "tenantId": {"entityType": "TENANT", "id": "tenant-id"},
        "configuration": {"widgets": {"old": {}}},
        "assignedCustomers": [],
    }

    prepared = prepare_dashboard_payload(payload, existing_dashboard=existing)

    assert prepared["id"] == {"entityType": "DASHBOARD", "id": "existing-id"}
    assert prepared["createdTime"] == 123
    assert prepared["tenantId"] == {"entityType": "TENANT", "id": "tenant-id"}
    assert prepared["title"] == "Soil Sensors by Block"
    assert prepared["name"] == "Soil Sensors by Block"
    assert prepared["configuration"] == {"widgets": {"new": {}}}


def test_import_one_dashboard_uses_shared_authenticated_session() -> None:
    """Load the authenticated dashboard session once and thread it through the import flow."""
    globals_dict = import_dashboard.__globals__
    title_lookups: list[dict[str, object]] = []
    save_calls: list[dict[str, object]] = []

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return SimpleNamespace(
            base_url="https://thingsboard.example.invalid",
            headers={"X-Authorization": "Bearer test"},
            ssl_context=None,
            auth_mode="token",
            has_refresh_token=False,
        )

    def fake_load_json_object(_path: Path) -> dict[str, object]:
        """Stub JSON loader returning a sample dashboard payload."""
        return {"title": "Sensors Map", "configuration": {"widgets": {}}}

    def fake_find_dashboard_id_by_title(**kwargs: object) -> None:
        """Stub dashboard ID lookup that records calls and returns None (not found)."""
        title_lookups.append(dict(kwargs))
        return None

    def fake_save_dashboard(**kwargs: object) -> dict[str, object]:
        """Stub dashboard save that records calls and returns a created dashboard ID."""
        save_calls.append(dict(kwargs))
        return {"id": {"id": "dash-1"}}

    def fake_prepare_dashboard_payload(
        payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
    ) -> dict[str, object]:
        """Stub payload preparer that asserts no existing dashboard and returns the payload."""
        assert existing_dashboard is None
        return dict(payload)

    original_load_authenticated_session = globals_dict["load_authenticated_session"]
    original_load_json_object = globals_dict["load_json_object"]
    original_find_dashboard_id_by_title = globals_dict["find_dashboard_id_by_title"]
    original_save_dashboard = globals_dict["save_dashboard"]
    original_prepare_dashboard_payload = globals_dict["prepare_dashboard_payload"]

    try:
        globals_dict["load_authenticated_session"] = fake_load_authenticated_session
        globals_dict["load_json_object"] = fake_load_json_object
        globals_dict["find_dashboard_id_by_title"] = fake_find_dashboard_id_by_title
        globals_dict["save_dashboard"] = fake_save_dashboard
        globals_dict["prepare_dashboard_payload"] = fake_prepare_dashboard_payload

        result = import_dashboard(
            config_path=Path("dashboard/credentials.yaml"),
            dashboard_path=Path("dashboards/sensors-map.json"),
            replace_existing=False,
            page_size=50,
        )
    finally:
        globals_dict["load_authenticated_session"] = original_load_authenticated_session
        globals_dict["load_json_object"] = original_load_json_object
        globals_dict["find_dashboard_id_by_title"] = original_find_dashboard_id_by_title
        globals_dict["save_dashboard"] = original_save_dashboard
        globals_dict["prepare_dashboard_payload"] = original_prepare_dashboard_payload

    assert title_lookups == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "title": "Sensors Map",
            "page_size": 50,
        }
    ]
    assert save_calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "payload": {"title": "Sensors Map", "configuration": {"widgets": {}}},
        }
    ]
    assert result == {
        "title": "Sensors Map",
        "dashboard_id": "dash-1",
        "action": "created",
        "source_file": "dashboards/sensors-map.json",
    }


def test_main_writes_output_via_shared_json_helper(tmp_path: Path) -> None:
    """Write CLI output through the shared JSON helper instead of formatting inline."""
    globals_dict = main.__globals__
    output_path = tmp_path / "import-results.json"
    expected_result = {
        "title": "Sensors Map",
        "dashboard_id": "dash-1",
        "action": "created",
        "source_file": "dashboards/sensors-map.json",
    }
    write_calls: list[tuple[Path, object]] = []

    def fake_parse_args(_self: object) -> SimpleNamespace:
        """Stub argument parser returning a fixed CLI namespace."""
        return SimpleNamespace(
            config=Path("dashboard/credentials.yaml"),
            dashboard=[Path("dashboards/sensors-map.json")],
            replace_existing=False,
            page_size=50,
            output=output_path,
        )

    def fake_import_dashboard(**_kwargs: object) -> dict[str, object]:
        """Stub dashboard import that returns the expected result."""
        return dict(expected_result)

    def fake_write_json(path: Path, payload: object) -> None:
        """Stub JSON writer that records write calls."""
        write_calls.append((path, payload))

    original_parse_args = globals_dict["argparse"].ArgumentParser.parse_args
    original_import_dashboard = globals_dict["import_dashboard"]
    original_write_json = globals_dict["write_json"]

    try:
        globals_dict["argparse"].ArgumentParser.parse_args = fake_parse_args
        globals_dict["import_dashboard"] = fake_import_dashboard
        globals_dict["write_json"] = fake_write_json

        exit_code = main()
    finally:
        globals_dict["argparse"].ArgumentParser.parse_args = original_parse_args
        globals_dict["import_dashboard"] = original_import_dashboard
        globals_dict["write_json"] = original_write_json

    assert exit_code == 0
    assert write_calls == [(output_path, [expected_result])]
