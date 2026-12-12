"""Regression coverage for shared ThingsBoard dashboard command orchestration."""

from __future__ import annotations

import argparse
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from sensors.dashboard.thingsboard import replace_thingsboard_dashboard as replace_command
from sensors.dashboard.thingsboard import thingsboard_dashboard_command as command_owner
from sensors.dashboard.thingsboard import thingsboard_import_dashboard as import_command


DASHBOARD_GENERATOR_MODULES = (
    "sensors.dashboard.thingsboard.device_health.generate_dashboard",
    "sensors.dashboard.thingsboard.soil.generate_matric_co2_by_block_slope_dashboard",
    "sensors.dashboard.thingsboard.soil.generate_sensors_by_block_dashboard",
)

LAYOUT_PRESERVING_DASHBOARD_GENERATOR_MODULES = (
    "sensors.dashboard.thingsboard.soil.generate_matric_co2_by_block_slope_dashboard",
    "sensors.dashboard.thingsboard.soil.generate_sensors_by_block_dashboard",
)


def test_dashboard_generators_use_canonical_json_command_owners_without_a_facade() -> None:
    """Keep each generator on its matching direct JSON or command owner."""

    assert find_spec("sensors.thingsboard.thingsboard_dashboard_generation_io") is None

    for module_name in DASHBOARD_GENERATOR_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_repo_root" not in source
        assert "thingsboard_dashboard_generation_io" not in source

    for module_name in LAYOUT_PRESERVING_DASHBOARD_GENERATOR_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "run_generated_dashboard_main as _run_generated_dashboard_main" in source
        assert "write_generated_dashboard_from_json" not in source
        assert "argparse.ArgumentParser()" not in source
        assert "def main(" not in source
        assert "write_json" not in source

    device_health_spec = find_spec(
        "sensors.dashboard.thingsboard.device_health.generate_dashboard"
    )
    assert device_health_spec is not None
    assert device_health_spec.origin is not None
    device_health_source = Path(device_health_spec.origin).read_text(encoding="utf-8")
    assert (
        "run_generated_dashboard_main as _run_generated_dashboard_main" in device_health_source
    )
    assert "def main(" not in device_health_source
    assert "from common.io.json_helpers import" not in device_health_source


def test_shared_command_parses_common_arguments_and_emits_results(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pass common flags to one policy operation, then print and persist its result."""

    calls: list[tuple[object, ...]] = []
    writes: list[tuple[Path, object]] = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", required=True)

    def operation(args: argparse.Namespace) -> command_owner.DashboardCommandResult:
        """Record parsed shared and policy arguments and return a sample result."""

        calls.append(
            (
                args.policy,
                args.config,
                args.page_size,
                args.replace_layout,
                args.output,
            )
        )
        return command_owner.DashboardCommandResult(
            payload={"action": "updated"},
            output_lines=("updated: first", "updated: second"),
        )

    monkeypatch.setattr(
        command_owner,
        "_write_json",
        lambda path, payload: writes.append((path, payload)),
    )
    command = command_owner.build_dashboard_command(
        parser,
        operation,
        failure_label="Test dashboard command",
    )

    assert (
        command(
            (
                "--policy",
                "rename",
                "--config",
                "tenant.yaml",
                "--page-size",
                "25",
                "--replace-layout",
                "--output",
                "result.json",
            )
        )
        == 0
    )
    assert calls == [
        ("rename", Path("tenant.yaml"), 25, True, Path("result.json")),
    ]
    assert writes == [(Path("result.json"), {"action": "updated"})]
    assert capsys.readouterr().out == "updated: first\nupdated: second\n"


def test_shared_command_reports_http_status_reason_and_body(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Consume and close an HTTP failure body while preserving exact command context."""

    body = BytesIO(b'{"error":"dashboard rejected"}')
    error = HTTPError(
        "https://thingsboard.example.invalid/api/dashboard",
        409,
        "Conflict",
        {},
        body,
    )

    def fail(_args: argparse.Namespace) -> command_owner.DashboardCommandResult:
        """Raise the prepared dashboard HTTP error."""

        raise error

    command = command_owner.build_dashboard_command(
        argparse.ArgumentParser(),
        fail,
        failure_label="ThingsBoard dashboard import",
    )

    assert command(()) == 1
    assert body.closed is True
    assert capsys.readouterr().err == (
        "ThingsBoard dashboard import failed: HTTP 409: Conflict "
        'body={"error":"dashboard rejected"}\n'
    )


def test_shared_command_reports_expected_non_http_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Map dashboard validation failures to one process-style failure result."""

    def fail(_args: argparse.Namespace) -> command_owner.DashboardCommandResult:
        """Raise a policy validation failure."""

        raise ValueError("dashboard identity changed")

    command = command_owner.build_dashboard_command(
        argparse.ArgumentParser(),
        fail,
        failure_label="ThingsBoard dashboard replace",
    )

    assert command(()) == 1
    assert capsys.readouterr().err == (
        "ThingsBoard dashboard replace failed: dashboard identity changed\n"
    )


def test_successful_output_write_failures_still_propagate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep result-artifact failures outside handled mutation-operation errors."""

    def fail_write(_path: Path, _payload: object) -> None:
        """Raise the result-artifact failure under test."""

        raise OSError("disk full")

    monkeypatch.setattr(
        command_owner,
        "_write_json",
        fail_write,
    )
    command = command_owner.build_dashboard_command(
        argparse.ArgumentParser(),
        lambda _args: command_owner.DashboardCommandResult({}, ()),
        failure_label="Test dashboard command",
    )

    with pytest.raises(OSError, match="disk full"):
        command(("--output", "result.json"))


def test_import_command_keeps_multi_dashboard_policy_and_exact_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pass each import path through direct policy while sharing command dispatch."""

    calls: list[dict[str, object]] = []

    def import_dashboard(**kwargs: object) -> dict[str, object]:
        """Record one direct import and return a path-specific result."""

        calls.append(kwargs)
        dashboard_path = kwargs["dashboard_path"]
        assert isinstance(dashboard_path, Path)
        return {
            "title": dashboard_path.stem,
            "dashboard_id": f"id-{dashboard_path.stem}",
            "action": "updated",
            "source_file": str(dashboard_path),
        }

    monkeypatch.setattr(import_command, "import_dashboard", import_dashboard)

    assert (
        import_command.main(
            (
                "--dashboard",
                "first.json",
                "--dashboard",
                "second.json",
                "--config",
                "tenant.yaml",
                "--page-size",
                "25",
                "--replace-existing",
                "--replace-layout",
            )
        )
        == 0
    )
    assert calls == [
        {
            "config_path": Path("tenant.yaml"),
            "dashboard_path": Path("first.json"),
            "replace_existing": True,
            "page_size": 25,
            "replace_layout": True,
        },
        {
            "config_path": Path("tenant.yaml"),
            "dashboard_path": Path("second.json"),
            "replace_existing": True,
            "page_size": 25,
            "replace_layout": True,
        },
    ]
    assert capsys.readouterr().out == (
        "updated: first [id-first]\nupdated: second [id-second]\n"
    )


def test_replace_command_keeps_current_title_and_identity_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pass replacement policy arguments and retain the old-to-new summary shape."""

    calls: list[dict[str, object]] = []

    def replace_dashboard(**kwargs: object) -> dict[str, object]:
        """Record direct replacement policy and return its stable result."""

        calls.append(kwargs)
        return {
            "title": "New title",
            "previous_title": "Old title",
            "dashboard_id": "dash-1",
            "action": "updated",
            "source_file": "new.json",
        }

    monkeypatch.setattr(replace_command, "replace_dashboard", replace_dashboard)

    assert (
        replace_command.main(
            (
                "--current-title",
                "Old title",
                "--dashboard",
                "new.json",
                "--config",
                "tenant.yaml",
                "--page-size",
                "50",
                "--replace-layout",
            )
        )
        == 0
    )
    assert calls == [
        {
            "config_path": Path("tenant.yaml"),
            "current_title": "Old title",
            "dashboard_path": Path("new.json"),
            "page_size": 50,
            "replace_layout": True,
        }
    ]
    assert capsys.readouterr().out == "updated: Old title -> New title [dash-1]\n"


def test_command_owner_exports_only_shared_result_and_construction_contracts() -> None:
    """Keep handled-error and JSON-output internals off the public surface."""

    assert command_owner.__all__ == [
        "DashboardCommandResult",
        "build_dashboard_command",
    ]


def test_mutation_commands_do_not_restore_local_error_or_output_lifecycles() -> None:
    """Keep shared error mapping and JSON result writes out of both policy callers."""

    for module in (import_command, replace_command):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "except HTTPError" not in source
        assert "except URLError" not in source
        assert "write_json" not in source
        assert "build_dashboard_command as _build_dashboard_command" in source
