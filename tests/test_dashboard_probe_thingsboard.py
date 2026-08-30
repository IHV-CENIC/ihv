"""ThingsBoard authentication, client transport, and inventory regressions."""

from __future__ import annotations

import argparse
from importlib.util import find_spec
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from dashboard import inventory_command
from dashboard.thingsboard import (
    thingsboard_auth,
    thingsboard_dashboards,
    thingsboard_entities,
    thingsboard_inventory,
    thingsboard_telemetry_keys,
    thingsboard_transport,
    thingsboard_variables,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.thingsboard_test_support import patch_function_globals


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
        "session_list_request",
        "session_object_request",
        "session_request",
    ):
        assert name not in thingsboard_inventory.__dict__
    assert set(thingsboard_inventory.__all__) == {"collect_inventory", "print_summary"}
    assert inventory_command.__all__ == [
        "add_inventory_config_argument",
        "build_summary_inventory_command",
        "build_variable_inventory_command",
    ]

    assert find_spec("dashboard.thingsboard.thingsboard_api") is None
    assert find_spec("dashboard.thingsboard.thingsboard_inventory_command") is None
    assert find_spec("dashboard.variable_inventory_command") is None
    for name in (
        "ThingsBoardSession",
        "api_request",
        "session_list_request",
        "session_object_request",
        "session_request",
    ):
        assert name not in thingsboard_auth.__dict__
    assert set(thingsboard_auth.__all__) == {
        "THINGSBOARD_CREDENTIALS_PATH",
        "fetch_current_user",
        "load_authenticated_session",
        "login_headers",
    }
    for name in ("Request", "dataclass", "urlopen"):
        assert name not in thingsboard_transport.__dict__
    assert set(thingsboard_transport.__all__) == {
        "ThingsBoardSession",
        "api_request",
        "session_list_request",
        "session_object_request",
        "session_request",
    }
    assert thingsboard_entities.__all__ == ["entity_id_from_item", "entity_id_from_value"]
    assert "api_request" not in thingsboard_dashboards.__dict__
    assert set(thingsboard_dashboards.__all__) == {
        "fetch_dashboard",
        "fetch_dashboards",
        "fetch_all_dashboards",
        "find_dashboard_id_by_title",
        "save_dashboard",
    }


def test_inventory_command_owns_shared_success_and_failure_flow(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep common arguments, output, and handled errors out of inventory collectors."""

    output = tmp_path / "inventory.json"
    calls: list[tuple[Path, int]] = []
    summaries: list[dict[str, object]] = []

    def collect(config: Path, page_size: int) -> dict[str, object]:
        calls.append((config, page_size))
        return {"base_url": "https://thingsboard.example", "count": 2}

    parser = argparse.ArgumentParser()
    inventory_command.add_inventory_config_argument(
        parser,
        default=Path("default.yaml"),
    )
    parser.add_argument("--page-size", default=100, type=int)
    command = inventory_command.build_summary_inventory_command(
        parser,
        lambda args: collect(args.config, args.page_size),
        summaries.append,
        failure_label="Test inventory probe",
    )
    assert (
        command(
            (
                "--config",
                "credentials.yaml",
                "--page-size",
                "25",
                "--output",
                str(output),
            ),
        )
        == 0
    )
    assert calls == [(Path("credentials.yaml"), 25)]
    assert summaries == [{"base_url": "https://thingsboard.example", "count": 2}]
    assert output.read_text(encoding="utf-8") == (
        '{\n  "base_url": "https://thingsboard.example",\n  "count": 2\n}\n'
    )

    def fail(_config: Path, _page_size: int) -> dict[str, object]:
        raise ValueError("invalid credentials")

    failure_parser = argparse.ArgumentParser()
    inventory_command.add_inventory_config_argument(
        failure_parser,
        default=Path("default.yaml"),
    )
    failure_parser.add_argument("--page-size", default=100, type=int)
    failure_command = inventory_command.build_summary_inventory_command(
        failure_parser,
        lambda args: fail(args.config, args.page_size),
        summaries.append,
        failure_label="Test inventory probe",
    )
    assert failure_command(()) == 1
    assert "Test inventory probe failed: invalid credentials" in capsys.readouterr().err


def test_thingsboard_inventory_commands_keep_domain_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass ThingsBoard configuration and page size through both shared command callers."""

    access_calls: list[tuple[Path, int]] = []
    telemetry_calls: list[tuple[Path, int]] = []
    monkeypatch.setattr(
        thingsboard_inventory,
        "collect_inventory",
        lambda config, page_size: (
            access_calls.append((config, page_size)) or {"service": "thingsboard"}
        ),
    )
    monkeypatch.setattr(thingsboard_inventory, "print_summary", lambda _inventory: None)
    monkeypatch.setattr(
        thingsboard_telemetry_keys,
        "_collect_telemetry_inventory",
        lambda config, page_size: (
            telemetry_calls.append((config, page_size)) or {"service": "telemetry"}
        ),
    )
    monkeypatch.setattr(thingsboard_telemetry_keys, "print_summary", lambda _inventory: None)

    arguments = ("--config", "thingsboard.yaml", "--page-size", "25")
    assert thingsboard_inventory.main(arguments) == 0
    assert thingsboard_telemetry_keys.main(arguments) == 0
    assert access_calls == [(Path("thingsboard.yaml"), 25)]
    assert telemetry_calls == [(Path("thingsboard.yaml"), 25)]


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


def test_thingsboard_api_request_applies_an_optional_explicit_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass bounded device-token timeouts without changing the default request path."""

    calls: list[tuple[str, object, int | None]] = []

    class Response:
        """Provide the context-manager response shape used by urllib."""

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"accepted": true}'

    def urlopen(
        request: object,
        *,
        context: object,
        timeout: int | None = None,
    ) -> Response:
        calls.append((request.full_url, context, timeout))
        return Response()

    monkeypatch.setattr(thingsboard_transport, "_urlopen", urlopen)

    result = thingsboard_transport.api_request(
        base_url="https://thingsboard.example.invalid",
        path="/api/v1/token/telemetry",
        method="POST",
        headers={},
        ssl_context=None,
        payload={"temperature": 20},
        timeout_seconds=30,
    )

    assert result == {"accepted": True}
    assert calls == [("https://thingsboard.example.invalid/api/v1/token/telemetry", None, 30)]

    result = thingsboard_transport.api_request(
        base_url="https://thingsboard.example.invalid",
        path="/api/ruleChains",
        method="GET",
        headers={},
        ssl_context=None,
    )

    assert result == {"accepted": True}
    assert calls[-1] == ("https://thingsboard.example.invalid/api/ruleChains", None, None)

    with pytest.raises(ValueError, match="timeout_seconds must be positive"):
        thingsboard_transport.api_request(
            base_url="https://thingsboard.example.invalid",
            path="/api/test",
            method="GET",
            headers={},
            ssl_context=None,
            timeout_seconds=0,
        )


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


def test_thingsboard_session_object_request_reuses_dispatch_and_requires_an_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share required-object validation without losing endpoint diagnostics."""

    responses: list[object] = [{"accepted": True}, []]
    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> object:
        calls.append((session, dict(kwargs)))
        return responses.pop(0)

    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_object_request,
        {"session_request": fake_session_request},
    )
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )

    assert thingsboard_transport.session_object_request(
        session,
        path="/api/dashboard",
        method="POST",
        payload={"title": "Map"},
        error_message="dashboard response is not an object",
    ) == {"accepted": True}
    with pytest.raises(ValueError, match="dashboard response is not an object"):
        thingsboard_transport.session_object_request(
            session,
            path="/api/dashboard",
            method="GET",
            error_message="dashboard response is not an object",
        )
    assert calls == [
        (
            session,
            {
                "path": "/api/dashboard",
                "method": "POST",
                "payload": {"title": "Map"},
            },
        ),
        (
            session,
            {"path": "/api/dashboard", "method": "GET", "payload": None},
        ),
    ]


def test_thingsboard_session_list_request_reuses_dispatch_and_requires_a_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share required-list validation without losing endpoint diagnostics."""

    responses: list[object] = [["temperature"], {}]
    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> object:
        calls.append((session, dict(kwargs)))
        return responses.pop(0)

    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_list_request,
        {"session_request": fake_session_request},
    )
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )

    assert thingsboard_transport.session_list_request(
        session,
        path="/api/telemetry/keys",
        method="GET",
        error_message="telemetry keys are not a list",
    ) == ["temperature"]
    with pytest.raises(ValueError, match="telemetry keys are not a list"):
        thingsboard_transport.session_list_request(
            session,
            path="/api/telemetry/keys",
            method="GET",
            error_message="telemetry keys are not a list",
        )
    assert calls == [
        (
            session,
            {"path": "/api/telemetry/keys", "method": "GET", "payload": None},
        ),
        (
            session,
            {"path": "/api/telemetry/keys", "method": "GET", "payload": None},
        ),
    ]


def test_thingsboard_dashboard_client_uses_the_typed_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fetch dashboard pages through the direct dashboard-read client."""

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
        {"_session_object_request": fake_session_request},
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
                "error_message": ("ThingsBoard dashboard list did not return a page payload"),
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


def test_credential_file_locations_have_exactly_one_declaration_each() -> None:
    """Keep each credentials path on its loading owner so a move is a one-line change."""

    from dashboard.influxdb.influxdb_auth import INFLUXDB_CREDENTIALS_PATH

    assert thingsboard_auth.THINGSBOARD_CREDENTIALS_PATH == Path(
        "dashboard/thingsboard-credentials.secret.yaml"
    )
    assert INFLUXDB_CREDENTIALS_PATH == Path("dashboard/influxdb-credentials.secret.yaml")

    owners = {
        "thingsboard-credentials.secret.yaml": "dashboard/thingsboard/thingsboard_auth.py",
        "influxdb-credentials.secret.yaml": "dashboard/influxdb/influxdb_auth.py",
    }
    tracked = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "*.py"],
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    for filename, owner in owners.items():
        declaring = sorted(
            source
            for source in tracked
            if not source.startswith("tests/")
            and Path(source).is_file()
            and filename in Path(source).read_text(encoding="utf-8")
        )
        assert declaring == [owner], (filename, declaring)
