"""Validate shared local-archive installation runtime behavior."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dashboard.chirpstack.local_archive import compose_commands, installation_runtime
from dashboard.chirpstack.local_archive.installation_config import InstallationPaths


def _paths(tmp_path: Path) -> InstallationPaths:
    """Build installation paths rooted under the test's temporary directory."""

    return InstallationPaths(
        compose_dir=tmp_path / "compose",
        repo_root=tmp_path / "repo",
        backup_root=tmp_path / "backups",
    )


def test_compose_command_and_postgres_sql_select_the_intended_layers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build the Compose command from both file layers, and keep that builder separate."""

    paths = _paths(tmp_path)
    assert compose_commands.compose_command((paths.base_compose, paths.overlay), "config") == (
        "docker",
        "compose",
        "--file",
        str(paths.base_compose),
        "--file",
        str(paths.overlay),
        "config",
    )
    assert compose_commands.__all__ == ["compose_command"]
    assert not hasattr(installation_runtime, "compose_command")

    captured: dict[str, object] = {}

    def run(command: tuple[str, ...], **options: object) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured.update(options)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(installation_runtime.subprocess, "run", run)
    installation_runtime.run_compose(paths, "config")
    assert captured["command"] == (
        "docker",
        "compose",
        "--file",
        str(paths.base_compose),
        "--file",
        str(paths.overlay),
        "config",
    )

    captured.clear()
    installation_runtime.run_postgres_sql(paths, "chirpstack", "select 1;\n")

    assert captured == {
        "command": (
            "docker",
            "compose",
            "--file",
            str(paths.base_compose),
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            'psql --username "$POSTGRES_USER" --dbname chirpstack -v ON_ERROR_STOP=1',
        ),
        "cwd": paths.compose_dir,
        "input": "select 1;\n",
        "text": True,
        "check": True,
        "capture_output": True,
    }


def test_effective_gateway_qos_and_status_are_strictly_validated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Accept the effective gateway bridge settings only at QoS 1 with a persistent session."""

    paths = _paths(tmp_path)
    output = {
        "value": """
[integration.mqtt.auth.generic]
qos = 1
clean_session = false
client_id = "gateway-client"
"""
    }

    def run_compose(
        _paths: InstallationPaths,
        *_arguments: str,
        **_options: object,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess((), 0, stdout=output["value"], stderr="")

    monkeypatch.setattr(installation_runtime, "run_compose", run_compose)
    installation_runtime.verify_gateway_qos_config(
        paths,
        service="gateway",
        config_path="/gateway.toml",
        client_id="gateway-client",
    )

    output["value"] = output["value"].replace("qos = 1", "qos = 0")
    with pytest.raises(ValueError, match="QoS is not 1"):
        installation_runtime.verify_gateway_qos_config(
            paths,
            service="gateway",
            config_path="/gateway.toml",
            client_id="gateway-client",
        )

    output["value"] = '{"application_receipts": 4, "gateway_frames": 5}'
    assert installation_runtime.read_archive_status(paths) == {
        "application_receipts": 4,
        "gateway_frames": 5,
    }
    output["value"] = '{"application_receipts": true}'
    with pytest.raises(ValueError, match="invalid summary"):
        installation_runtime.read_archive_status(paths)


def test_live_receipt_wait_rejects_new_qos_zero_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail the receipt wait when new QoS-0 evidence appears, instead of reporting health."""

    paths = _paths(tmp_path)
    baseline = {
        "application_receipts": 4,
        "gateway_frames": 5,
        "application_qos0": 0,
        "gateway_qos0": 0,
    }
    fresh = {
        "application_receipts": 5,
        "gateway_frames": 6,
        "configuration_snapshots": 1,
        "application_qos0": 1,
        "gateway_qos0": 0,
    }
    ticks = iter((0.0, 0.1))
    monkeypatch.setattr(installation_runtime.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(installation_runtime, "read_archive_status", lambda _paths: fresh)

    with pytest.raises(ValueError, match="QoS-0"):
        installation_runtime.wait_for_live_receipts(
            paths,
            baseline=baseline,
            timeout_seconds=1,
        )
