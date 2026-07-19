"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from failure_logging_test_support import (
    setup_python_arg_logger_harness,
    setup_wrapped_command_alert_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_failure_log_args,
    wrapped_command_ok_alert_args,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_python_wrapper_persists_bundle_on_failure(tmp_path: Path) -> None:
    """Invoke the configured helper with the captured bundle after a child failure."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)
    helper_harness = setup_python_arg_logger_harness(
        tmp_path,
        executable_name="persist-helper.py",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
        base_env=alert_harness.env,
    )

    env = helper_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        PERSIST_PYTHON_K8S_LOGS_HELPER=helper_harness.executable,
        RESOURCE_NAME="demo-sts",
        RESOURCE_TYPE="statefulset",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            (
                "import sys; "
                "print('demo stdout'); "
                "print('demo stderr', file=sys.stderr); "
                "raise SystemExit(7)"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 7
    assert "demo stdout" in proc.stdout
    assert "demo stderr" in proc.stderr
    helper_lines = helper_harness.recorded_args()
    assert helper_lines[:7] == wrapped_command_failure_log_args(
        "statefulset",
        "demo-sts",
        "demo-ns",
        7,
    )
    assert helper_lines[7] == "--include-dir"
    assert helper_lines[8]
    alert_lines = alert_harness.recorded_args()
    expected_alert_args = wrapped_command_failure_alert_args(
        "statefulset",
        "demo-sts",
        "demo-ns",
        7,
    )
    assert alert_lines[: len(expected_alert_args)] == expected_alert_args
    assert alert_lines[len(expected_alert_args)] == "--details-file"
    assert alert_lines[len(expected_alert_args) + 1]


def test_python_wrapper_skips_helper_on_success(tmp_path: Path) -> None:
    """Leave the helper untouched when the wrapped command succeeds."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)
    helper_harness = setup_python_arg_logger_harness(
        tmp_path,
        executable_name="persist-helper.py",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
        base_env=alert_harness.env,
    )

    env = helper_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        PERSIST_PYTHON_K8S_LOGS_HELPER=helper_harness.executable,
        RESOURCE_NAME="demo-sts",
        RESOURCE_TYPE="statefulset",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            "print('ok')",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert proc.stdout.strip() == "ok"
    assert not helper_harness.log.exists()
    assert alert_harness.recorded_args() == wrapped_command_ok_alert_args(
        "statefulset",
        "demo-sts",
        "demo-ns",
    )


def test_python_wrapper_ignores_removed_compatibility_aliases(tmp_path: Path) -> None:
    """Use canonical defaults when only removed job and namespace aliases are set."""

    wrapper = REPO_ROOT / "scripts" / "run_with_python_failure_logging.py"
    helper_harness = setup_python_arg_logger_harness(
        tmp_path,
        executable_name="persist-helper.py",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
    )

    env = helper_harness.env_with(
        JOB_NAME="removed-alias",
        NAMESPACE="removed-alias",
        PERSIST_PYTHON_K8S_LOGS_HELPER=helper_harness.executable,
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(wrapper),
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(4)",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 4
    assert helper_harness.recorded_args()[:3] == [
        "pod",
        "demo-pod",
        "ihv-cenic",
    ]
