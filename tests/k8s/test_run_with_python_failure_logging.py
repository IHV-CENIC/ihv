"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from k8s.failure_logging import failure_log_python_commands as failure_commands
from k8s.failure_logging import run_with_python_failure_logging as failure_wrapper
from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_python_wrapper_persists_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke persistence through its package module without an executable override."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
    monkeypatch.setenv("PYTHONPATH", "external/package")

    failure_commands.persist_failure_logs(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert runner.calls[0].args == [
        sys.executable,
        "-m",
        "k8s.failure_logging.persist_k8s_failure_logs",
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
    expected_environment["PYTHONSAFEPATH"] = "1"
    expected_environment["PYTHONPATH"] = (
        f"{Path(failure_commands.__file__).resolve().parents[2]}:external/package"
    )
    assert runner.calls[0].kwargs == {
        "check": False,
        "env": expected_environment,
        "timeout": None,
    }


def test_python_wrapper_records_alerts_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke alerts through their package module without an executable override."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    failure_commands.record_alert_status(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert runner.calls[0].args == [
        sys.executable,
        "-m",
        "k8s.failure_logging.send_k8s_failure_alert",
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
    expected_environment["PYTHONSAFEPATH"] = "1"
    expected_environment["PYTHONPATH"] = str(
        Path(failure_commands.__file__).resolve().parents[2]
    )
    assert runner.calls[0].kwargs == {
        "check": False,
        "env": expected_environment,
        "timeout": None,
    }


def test_python_wrapper_separates_alert_identity_from_capture_target(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Use a stable alert owner without changing the concrete diagnostic target."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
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

    assert runner.calls[0].args[3:6] == [
        "pod",
        "map-dagster-run-pod-health-12345-abcd",
        "ihv-cenic",
    ]
    assert runner.calls[1].args[3:6] == [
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
    assert "k8s.failure_logging.persist_k8s_failure_logs" not in source
    assert "k8s.failure_logging.send_k8s_failure_alert" not in source
    assert "k8s.failure_logging.persist_k8s_failure_logs" in commands_source
    assert "k8s.failure_logging.send_k8s_failure_alert" in commands_source


def test_python_wrapper_manifest_consumers_use_the_package_entrypoint() -> None:
    """Launch the mounted wrapper as a package so its direct imports resolve."""

    repo_root = Path(__file__).resolve().parents[2]
    manifests = [
        repo_root / "ingestion/dagster/k8s/dagster-run-pod-health.yaml",
        repo_root / "notebooks" / "k8s" / "failure-log-validation-python-rclone.jobs.yaml",
        repo_root / "notebooks" / "k8s" / "jhub-hub-restart.yaml",
        repo_root / "storage" / "k8s" / "s3-to-cephfs-cronjob.yaml",
    ]
    for manifest in manifests:
        source = manifest.read_text(encoding="utf-8")
        assert "/k8s/failure_logging/run_with_python_failure_logging.py" not in source
        assert "k8s.failure_logging.run_with_python_failure_logging" in source

    for manifest in [repo_root / "notebooks/k8s/jhub-hub-restart.yaml"]:
        source = manifest.read_text(encoding="utf-8")
        assert "from k8s.runtime.k8s_service_account import" in source
        assert "ctx = build_service_account_ssl_context()" in source


def test_logging_helper_deadline_keeps_failure_status_available(tmp_path, monkeypatch, capsys):
    """A stalled diagnostic helper returns after its own bounded deadline."""
    (tmp_path / "slow_diagnostic.py").write_text("import time; time.sleep(10)\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("PERSIST_HELPER_TIMEOUT_SECONDS", "0.1")
    failure_commands._run_module(["slow_diagnostic"])
    assert "deadline" in capsys.readouterr().err


@pytest.mark.parametrize("handle_signal, expected", [(True, 23), (False, 143)])
def test_wrapper_forwards_termination_to_its_original_child(tmp_path, handle_signal, expected):
    """Kubernetes termination reaches the application and retains its chosen exit status."""
    import signal
    import subprocess

    handler = (
        "signal.signal(signal.SIGTERM, lambda *_: sys.exit(23)); " if handle_signal else ""
    )
    code = "import signal,sys,time; " + handler + "print('ready',flush=True); time.sleep(30)"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "k8s.failure_logging.run_with_python_failure_logging",
            "--",
            sys.executable,
            "-c",
            code,
        ],
        env={
            **os.environ,
            "SEND_FAILURE_ALERTS": "0",
            "PERSIST_FAILURE_LOGS": "0",
            "TMPDIR": str(tmp_path),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline() == "ready\n"
        process.send_signal(signal.SIGTERM)
        _, stderr = process.communicate(timeout=5)
        assert process.returncode == expected, stderr
        assert not list(tmp_path.iterdir())
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
