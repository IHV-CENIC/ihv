"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from scripts import failure_log_python_commands as failure_commands
from scripts import run_with_python_failure_logging as failure_wrapper


def test_python_wrapper_persists_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke persistence through its package module without an executable override."""

    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record the canonical persistence invocation without starting a subprocess."""

        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(failure_commands.subprocess, "run", fake_run)
    monkeypatch.setenv("PYTHONPATH", "mcp/src")

    failure_commands.persist_failure_logs(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert recorded["args"] == [
        sys.executable,
        "-m",
        "scripts.persist_k8s_failure_logs",
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--tail",
        "2000",
        "--include-dir",
        str(tmp_path),
    ]
    expected_environment = dict(os.environ)
    expected_environment["PYTHONPATH"] = "/:mcp/src"
    assert recorded["kwargs"] == {"check": False, "env": expected_environment}


def test_python_wrapper_records_alerts_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke alerts through their package module without an executable override."""

    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record the canonical alert invocation without starting a subprocess."""

        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(failure_commands.subprocess, "run", fake_run)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    failure_commands.record_alert_status(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert recorded["args"] == [
        sys.executable,
        "-m",
        "scripts.send_k8s_failure_alert",
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--status",
        "failing",
        "--exit-code",
        "7",
        "--details-file",
        str(tmp_path / "stderr.log"),
    ]
    expected_environment = dict(os.environ)
    expected_environment["PYTHONPATH"] = "/"
    assert recorded["kwargs"] == {"check": False, "env": expected_environment}


def test_python_wrapper_separates_alert_identity_from_capture_target(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Use a stable alert owner without changing the concrete diagnostic target."""

    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        """Record package invocations without starting helper subprocesses."""

        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(failure_commands.subprocess, "run", fake_run)
    monkeypatch.setenv("ALERT_RESOURCE_TYPE", "cronjob")
    monkeypatch.setenv("ALERT_RESOURCE_NAME", "map-dagster-run-pod-health")
    monkeypatch.setenv("ALERT_RESOURCE_NAMESPACE", "ihv-cenic")
    capture_target = failure_commands.FailureLogTarget(
        "pod",
        "map-dagster-run-pod-health-12345-abcd",
        "ihv-cenic",
    )

    failure_commands.persist_failure_logs(tmp_path, 1, capture_target)
    failure_commands.record_alert_status(tmp_path, 1, capture_target)

    assert calls[0][3:6] == [
        "pod",
        "map-dagster-run-pod-health-12345-abcd",
        "ihv-cenic",
    ]
    assert calls[1][3:6] == [
        "cronjob",
        "map-dagster-run-pod-health",
        "ihv-cenic",
    ]


def test_python_wrapper_main_preserves_a_failed_child_status(monkeypatch) -> None:
    """Keep the child status while forwarding its resolved target to both helpers."""

    persisted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    alerted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "persist_failure_logs",
        lambda *args: persisted.append(args),
    )
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "record_alert_status",
        lambda *args: alerted.append(args),
    )
    monkeypatch.setenv("K8S_NAMESPACE", "demo-ns")
    monkeypatch.setenv("RESOURCE_NAME", "demo-sts")
    monkeypatch.setenv("RESOURCE_TYPE", "statefulset")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(7)"]) == 7
    expected_target = failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns")
    assert persisted[0][1:] == (7, expected_target)
    assert alerted[0][1:] == (7, expected_target)


def test_python_wrapper_main_skips_persistence_after_success(monkeypatch) -> None:
    """Record an OK alert transition without persisting a successful child run."""

    persisted: list[object] = []
    alerted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "persist_failure_logs",
        lambda *args: persisted.append(args),
    )
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "record_alert_status",
        lambda *args: alerted.append(args),
    )
    monkeypatch.setenv("POD_NAME", "demo-pod")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(0)"]) == 0
    assert persisted == []
    expected_target = failure_commands.FailureLogTarget("pod", "demo-pod", "ihv-cenic")
    assert alerted[0][1:] == (0, expected_target)


def test_python_wrapper_keeps_helper_commands_outside_process_lifecycle_owner() -> None:
    """Keep package command ownership in its direct module without wrapper re-exports."""

    source = Path(failure_wrapper.__file__).read_text(encoding="utf-8")
    commands_source = Path(failure_commands.__file__).read_text(encoding="utf-8")

    assert "PERSIST_PYTHON_K8S_LOGS_HELPER" not in source
    assert "FAILURE_ALERT_HELPER" not in source
    assert "class FailureLogTarget" not in source
    assert not hasattr(failure_wrapper, "FailureLogTarget")
    assert "scripts.persist_k8s_failure_logs" not in source
    assert "scripts.send_k8s_failure_alert" not in source
    assert "scripts.persist_k8s_failure_logs" in commands_source
    assert "scripts.send_k8s_failure_alert" in commands_source


def test_python_wrapper_manifest_consumers_use_the_package_entrypoint() -> None:
    """Launch the mounted wrapper as a package so its direct imports resolve."""

    repo_root = Path(__file__).resolve().parents[1]
    manifests = [
        repo_root / "map" / "k8s" / "dagster.yaml",
        repo_root / "mcp" / "k8s" / "qdrant.yaml",
        repo_root / "notebooks" / "k8s" / "failure-log-validation-python-rclone.jobs.yaml",
        repo_root / "notebooks" / "k8s" / "jhub-hub-restart.yaml",
        repo_root / "storage" / "k8s" / "s3-to-cephfs-cronjob.yaml",
    ]
    for manifest in manifests:
        source = manifest.read_text(encoding="utf-8")
        assert "/scripts/run_with_python_failure_logging.py" not in source
        assert "scripts.run_with_python_failure_logging" in source

    for manifest in manifests[1:4:2]:
        source = manifest.read_text(encoding="utf-8")
        assert "from scripts.k8s_service_account import" in source
        assert "ctx = build_service_account_ssl_context()" in source
