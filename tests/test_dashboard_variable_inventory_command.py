"""Coverage for the shared dashboard variable-inventory command lifecycle."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from dashboard import variable_inventory_command
from dashboard.influxdb import influxdb_variables
from dashboard.thingsboard import thingsboard_variables


def test_shared_command_writes_canonical_json_and_markdown(tmp_path: Path) -> None:
    """Own common destinations while passing service arguments to the collector."""

    json_output = tmp_path / "variables.json"
    markdown_output = tmp_path / "VARIABLES"
    calls: list[str] = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", required=True)

    result = variable_inventory_command.run_variable_inventory_cli(
        parser,
        lambda args: calls.append(args.scope) or {"scope": args.scope},
        lambda inventory: f"# Variables\n\n- Scope: `{inventory['scope']}`\n",
        failure_label="Test variable probe",
        argv=(
            "--scope",
            "vineyard",
            "--json-output",
            str(json_output),
            "--variables-output",
            str(markdown_output),
        ),
    )

    assert result == 0
    assert calls == ["vineyard"]
    assert json_output.read_text(encoding="utf-8") == '{\n  "scope": "vineyard"\n}\n'
    assert markdown_output.read_text(encoding="utf-8") == (
        "# Variables\n\n- Scope: `vineyard`\n"
    )


def test_shared_command_prints_markdown_and_handles_collection_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Preserve stdout success and stderr failure behavior without service copies."""

    assert (
        variable_inventory_command.run_variable_inventory_cli(
            argparse.ArgumentParser(),
            lambda _args: {"status": "ready"},
            lambda _inventory: "# Ready\n",
            failure_label="Test variable probe",
            argv=(),
        )
        == 0
    )
    assert capsys.readouterr().out == "# Ready\n"

    def fail(_args: argparse.Namespace) -> dict[str, object]:
        """Raise one handled collector error."""

        raise ValueError("invalid credentials")

    assert (
        variable_inventory_command.run_variable_inventory_cli(
            argparse.ArgumentParser(),
            fail,
            lambda _inventory: "unused",
            failure_label="Test variable probe",
            argv=(),
        )
        == 1
    )
    assert capsys.readouterr().err == "Test variable probe failed: invalid credentials\n"


def test_influxdb_command_keeps_domain_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass InfluxDB configuration, bucket, and range through the shared lifecycle."""

    calls: list[tuple[Path, str, str]] = []
    monkeypatch.setattr(
        influxdb_variables,
        "_collect_inventory",
        lambda config, bucket, range_start: (
            calls.append((config, bucket, range_start)) or {"service": "influxdb"}
        ),
    )
    monkeypatch.setattr(
        influxdb_variables,
        "_render_variables_markdown",
        lambda _inventory: "# InfluxDB Variables\n",
    )

    assert (
        influxdb_variables.main(
            (
                "--config",
                "influx.yaml",
                "--bucket",
                "weather",
                "--range-start",
                "-30d",
            )
        )
        == 0
    )
    assert calls == [(Path("influx.yaml"), "weather", "-30d")]


def test_thingsboard_command_keeps_domain_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass ThingsBoard configuration and page size through the shared lifecycle."""

    calls: list[tuple[Path, int]] = []
    monkeypatch.setattr(
        thingsboard_variables,
        "collect_inventory",
        lambda config, page_size: (
            calls.append((config, page_size)) or {"service": "thingsboard"}
        ),
    )
    monkeypatch.setattr(
        thingsboard_variables,
        "render_markdown",
        lambda _inventory: "# ThingsBoard Variables\n",
    )

    assert (
        thingsboard_variables.main(("--config", "thingsboard.yaml", "--page-size", "25")) == 0
    )
    assert calls == [(Path("thingsboard.yaml"), 25)]
