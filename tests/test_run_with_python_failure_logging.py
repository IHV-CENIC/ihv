"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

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

    monkeypatch.setattr(failure_wrapper.subprocess, "run", fake_run)
    monkeypatch.setenv("PYTHONPATH", "mcp/src")

    failure_wrapper._persist_failure_logs(
        tmp_path,
        7,
        failure_wrapper.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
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

    monkeypatch.setattr(failure_wrapper.subprocess, "run", fake_run)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    failure_wrapper._record_alert_status(
        tmp_path,
        7,
        failure_wrapper.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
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


def test_python_wrapper_main_preserves_a_failed_child_status(monkeypatch) -> None:
    """Keep the child status while forwarding its resolved target to both helpers."""

    persisted: list[tuple[Path, int, failure_wrapper.FailureLogTarget]] = []
    alerted: list[tuple[Path, int, failure_wrapper.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper, "_persist_failure_logs", lambda *args: persisted.append(args)
    )
    monkeypatch.setattr(
        failure_wrapper, "_record_alert_status", lambda *args: alerted.append(args)
    )
    monkeypatch.setenv("K8S_NAMESPACE", "demo-ns")
    monkeypatch.setenv("RESOURCE_NAME", "demo-sts")
    monkeypatch.setenv("RESOURCE_TYPE", "statefulset")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(7)"]) == 7
    expected_target = failure_wrapper.FailureLogTarget("statefulset", "demo-sts", "demo-ns")
    assert persisted[0][1:] == (7, expected_target)
    assert alerted[0][1:] == (7, expected_target)


def test_python_wrapper_main_skips_persistence_after_success(monkeypatch) -> None:
    """Record an OK alert transition without persisting a successful child run."""

    persisted: list[object] = []
    alerted: list[tuple[Path, int, failure_wrapper.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper, "_persist_failure_logs", lambda *args: persisted.append(args)
    )
    monkeypatch.setattr(
        failure_wrapper, "_record_alert_status", lambda *args: alerted.append(args)
    )
    monkeypatch.setenv("POD_NAME", "demo-pod")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(0)"]) == 0
    assert persisted == []
    expected_target = failure_wrapper.FailureLogTarget("pod", "demo-pod", "ihv-cenic")
    assert alerted[0][1:] == (0, expected_target)


def test_python_wrapper_does_not_restore_executable_override_names() -> None:
    """Keep persistence and alert execution on the package-only command boundary."""

    source = Path(failure_wrapper.__file__).read_text(encoding="utf-8")

    assert "PERSIST_PYTHON_K8S_LOGS_HELPER" not in source
    assert "FAILURE_ALERT_HELPER" not in source
    assert "scripts.persist_k8s_failure_logs" in source
    assert "scripts.send_k8s_failure_alert" in source
