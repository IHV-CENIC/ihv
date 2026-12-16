"""ThingsBoard probe ownership boundaries, command lifecycle, and credential paths."""

from __future__ import annotations

import argparse
from importlib.util import find_spec
from pathlib import Path
import subprocess

import pytest

from sensors.inventory import inventory_command
from sensors.thingsboard import (
    thingsboard_auth,
    thingsboard_entities,
    thingsboard_inventory,
    thingsboard_telemetry_keys,
    thingsboard_transport,
)
from sensors.thingsboard import thingsboard_dashboards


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

    assert find_spec("sensors.thingsboard.thingsboard_api") is None
    assert find_spec("sensors.thingsboard.thingsboard_inventory_command") is None
    assert find_spec("sensors.dashboard.variable_inventory_command") is None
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


def test_credential_file_locations_have_exactly_one_declaration_each() -> None:
    """Keep each credentials path on its loading owner so a move is a one-line change."""

    from sensors.influxdb.management.influxdb_auth import INFLUXDB_CREDENTIALS_PATH

    assert thingsboard_auth.THINGSBOARD_CREDENTIALS_PATH == Path(
        "_private/credentials/thingsboard-credentials.secret.yaml"
    )
    assert INFLUXDB_CREDENTIALS_PATH == Path(
        "_private/credentials/influxdb-credentials.secret.yaml"
    )

    owners = {
        "thingsboard-credentials.secret.yaml": "sensors/thingsboard/thingsboard_auth.py",
        "influxdb-credentials.secret.yaml": "sensors/influxdb/management/influxdb_auth.py",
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
