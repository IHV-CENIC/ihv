"""Tests for direct ThingsBoard dashboard import owners and command composition."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from dashboard.thingsboard import (
    compare_thingsboard_dashboard_exports,
    replace_thingsboard_dashboard,
    thingsboard_dashboard_payloads,
    thingsboard_import_dashboard,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_dashboard_payloads import (
    prepare_dashboard_payload,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    find_dashboard_id_by_title,
    save_dashboard,
)
from dashboard.thingsboard.thingsboard_import_dashboard import (
    import_dashboard,
    main,
)
from tests.thingsboard_test_support import patch_function_globals


def test_find_dashboard_id_by_title_uses_full_dashboard_loader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Find exact titles through the canonical full ThingsBoard dashboard loader."""
    calls: list[tuple[ThingsBoardSession, int]] = []

    def fake_fetch_all_dashboards(
        session: ThingsBoardSession,
        *,
        page_size: int,
    ) -> list[dict[str, object]]:
        """Stub full dashboard fetch that records its call and returns every summary."""
        calls.append((session, page_size))
        return [
            {"title": "Device Health", "id": {"id": "dash-1"}},
            {"title": "Soil Sensors by Block", "id": {"id": "dash-2"}},
        ]

    patch_function_globals(
        monkeypatch,
        find_dashboard_id_by_title,
        {"fetch_all_dashboards": fake_fetch_all_dashboards},
    )
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    dashboard_id = find_dashboard_id_by_title(
        session,
        title="Soil Sensors by Block",
        page_size=1,
    )

    assert dashboard_id == "dash-2"
    assert calls == [(session, 1)]
    assert "find_dashboard_id_in_page" not in thingsboard_import_dashboard.__dict__


def test_save_dashboard_uses_direct_dashboard_endpoint_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send dashboard saves through the direct endpoint owner."""
    calls: list[tuple[ThingsBoardSession, str, str, dict[str, object]]] = []
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    payload = {"title": "Sensors Map", "configuration": {"widgets": {}}}

    def fake_session_request(
        current_session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: dict[str, object],
    ) -> dict[str, object]:
        """Record one direct dashboard save request."""
        calls.append((current_session, path, method, payload))
        return {"id": {"id": "dash-1"}}

    patch_function_globals(
        monkeypatch,
        save_dashboard,
        {"_session_request": fake_session_request},
    )

    saved = save_dashboard(session, payload=payload)

    assert saved == {"id": {"id": "dash-1"}}
    assert calls == [(session, "/api/dashboard", "POST", payload)]


def test_dashboard_commands_do_not_reexport_payload_or_endpoint_owners() -> None:
    """Keep import and replacement commands from becoming aggregate facades again."""
    direct_owner_symbols = {
        "LAYOUT_FIELDS",
        "REPO_CONTROLLED_FIELDS",
        "SYSTEM_ASSIGNED_FIELDS",
        "WEATHER_STATION_TITLE",
        "dashboard_title",
        "find_dashboard_id_by_title",
        "prepare_dashboard_payload",
        "preserve_weather_station_layout",
        "save_dashboard",
    }
    assert direct_owner_symbols.isdisjoint(compare_thingsboard_dashboard_exports.__dict__)
    assert direct_owner_symbols.isdisjoint(thingsboard_import_dashboard.__dict__)
    assert direct_owner_symbols.isdisjoint(replace_thingsboard_dashboard.__dict__)
    assert thingsboard_dashboard_payloads.__all__ == [
        "REPO_CONTROLLED_FIELDS",
        "dashboard_title",
        "prepare_dashboard_payload",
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


def test_prepare_weather_station_payload_preserves_live_widget_layout() -> None:
    """Routine Weather Station imports retain user-arranged widget coordinates."""
    dashboard = {
        "title": "Weather Station",
        "configuration": {
            "widgets": {"rain": {"row": 0, "col": 0, "sizeX": 6, "sizeY": 6}},
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "rain": {
                                    "row": 0,
                                    "col": 0,
                                    "sizeX": 6,
                                    "sizeY": 6,
                                    "mobileHeight": None,
                                }
                            }
                        }
                    }
                }
            },
        },
    }
    existing = {
        "configuration": {
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "rain": {
                                    "row": 24,
                                    "col": 12,
                                    "sizeX": 12,
                                    "sizeY": 8,
                                    "mobileHeight": 7,
                                }
                            }
                        }
                    }
                }
            },
        }
    }

    prepared = prepare_dashboard_payload(dashboard, existing_dashboard=existing)

    expected = {"row": 24, "col": 12, "sizeX": 12, "sizeY": 8, "mobileHeight": 7}
    assert (
        prepared["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]["rain"]
        == expected
    )
    assert {
        key: prepared["configuration"]["widgets"]["rain"][key] for key in expected
    } == expected
    replaced = prepare_dashboard_payload(
        dashboard,
        existing_dashboard=existing,
        preserve_live_weather_station_layout=False,
    )
    assert (
        replaced["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]["rain"][
            "row"
        ]
        == 0
    )


def test_import_one_dashboard_uses_shared_authenticated_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load the authenticated dashboard session once and thread it through the import flow."""
    title_lookups: list[tuple[SimpleNamespace, str, int]] = []
    save_calls: list[tuple[SimpleNamespace, dict[str, object]]] = []
    session = SimpleNamespace(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )

    def fake_load_authenticated_session(_path: Path) -> SimpleNamespace:
        """Stub authenticated session loader returning a test session."""
        return session

    def fake_load_json_object(_path: Path) -> dict[str, object]:
        """Stub JSON loader returning a sample dashboard payload."""
        return {"title": "Sensors Map", "configuration": {"widgets": {}}}

    def fake_find_dashboard_id_by_title(
        current_session: SimpleNamespace,
        *,
        title: str,
        page_size: int,
    ) -> None:
        """Stub dashboard ID lookup that records calls and returns None (not found)."""
        title_lookups.append((current_session, title, page_size))
        return None

    def fake_save_dashboard(
        current_session: SimpleNamespace,
        *,
        payload: dict[str, object],
    ) -> dict[str, object]:
        """Stub dashboard save that records calls and returns a created dashboard ID."""
        save_calls.append((current_session, payload))
        return {"id": {"id": "dash-1"}}

    def fake_prepare_dashboard_payload(
        payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
        preserve_live_weather_station_layout: bool,
    ) -> dict[str, object]:
        """Stub payload preparer that asserts no existing dashboard and returns the payload."""
        assert existing_dashboard is None
        assert preserve_live_weather_station_layout is True
        return dict(payload)

    patch_function_globals(
        monkeypatch,
        import_dashboard,
        {
            "_load_authenticated_session": fake_load_authenticated_session,
            "load_json_object": fake_load_json_object,
            "_find_dashboard_id_by_title": fake_find_dashboard_id_by_title,
            "_save_dashboard": fake_save_dashboard,
            "_prepare_dashboard_payload": fake_prepare_dashboard_payload,
        },
    )

    result = import_dashboard(
        config_path=Path("dashboard/credentials.yaml"),
        dashboard_path=Path("dashboards/sensors-map.json"),
        replace_existing=False,
        page_size=50,
        replace_layout=False,
    )

    assert title_lookups == [(session, "Sensors Map", 50)]
    assert save_calls == [
        (session, {"title": "Sensors Map", "configuration": {"widgets": {}}})
    ]
    assert result == {
        "title": "Sensors Map",
        "dashboard_id": "dash-1",
        "action": "created",
        "source_file": "dashboards/sensors-map.json",
    }


def test_main_writes_output_via_shared_json_helper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
            replace_layout=False,
            page_size=50,
            output=output_path,
        )

    def fake_import_dashboard(**_kwargs: object) -> dict[str, object]:
        """Stub dashboard import that returns the expected result."""
        return dict(expected_result)

    def fake_write_json(path: Path, payload: object) -> None:
        """Stub JSON writer that records write calls."""
        write_calls.append((path, payload))

    monkeypatch.setattr(globals_dict["argparse"].ArgumentParser, "parse_args", fake_parse_args)
    patch_function_globals(
        monkeypatch,
        main,
        {
            "import_dashboard": fake_import_dashboard,
            "write_json": fake_write_json,
        },
    )

    exit_code = main()

    assert exit_code == 0
    assert write_calls == [(output_path, [expected_result])]
