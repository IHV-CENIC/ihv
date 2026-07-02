"""Regression coverage for the Kubernetes failure-log wrapper script."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_logging_test_support import (
    setup_shell_arg_logger_harness,
    setup_wrapped_command_alert_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_failure_log_shell_args,
    wrapped_command_ok_alert_args,
)
from failure_log_kubectl_test_support import write_current_pod_job_lookup_kubectl_fake


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wrap_k8s_job_with_logging_targets_explicit_workload(tmp_path: Path) -> None:
    """Persist logs for an explicitly configured workload resource on command failure."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)
    helper_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "persist-helper.sh",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
        base_env=alert_harness.env,
    )

    env = helper_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        PERSIST_K8S_LOGS_HELPER=helper_harness.executable,
        RESOURCE_NAME="demo-sts",
        RESOURCE_TYPE="statefulset",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 7"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 7
    assert helper_harness.recorded_args() == [
        wrapped_command_failure_log_shell_args(
            "statefulset",
            "demo-sts",
            "demo-ns",
            7,
        )
    ]
    assert alert_harness.recorded_args() == wrapped_command_failure_alert_args(
        "statefulset",
        "demo-sts",
        "demo-ns",
        7,
    )


def test_wrap_k8s_job_with_logging_uses_current_job_when_available(
    tmp_path: Path,
) -> None:
    """Resolve the owning Job from the running pod when no explicit target is set."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    fake_bin = tmp_path / "bin"
    helper_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=fake_bin / "persist-helper.sh",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
        prepend_executable_dir_to_path=True,
    )

    write_current_pod_job_lookup_kubectl_fake(fake_bin / "kubectl")

    env = helper_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        PERSIST_K8S_LOGS_HELPER=helper_harness.executable,
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 9"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 9
    assert helper_harness.recorded_args() == [
        wrapped_command_failure_log_shell_args("job", "demo-job", "demo-ns", 9)
    ]


def test_wrap_k8s_job_with_logging_records_ok_status_on_success(tmp_path: Path) -> None:
    """Record OK alert state without persisting failure logs after command success."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)

    env = alert_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        RESOURCE_NAME="demo-sts",
        RESOURCE_TYPE="statefulset",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 0"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert alert_harness.recorded_args() == wrapped_command_ok_alert_args(
        "statefulset",
        "demo-sts",
        "demo-ns",
    )


def test_wrap_k8s_job_with_logging_ignores_removed_job_name_alias(
    tmp_path: Path,
) -> None:
    """Do not treat JOB_NAME as a compatibility alias for RESOURCE_NAME."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    helper_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "persist-helper.sh",
        log_name="helper.log",
        log_env_var="HELPER_LOG",
    )

    env = helper_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        JOB_NAME="removed-alias",
        PERSIST_K8S_LOGS_HELPER=helper_harness.executable,
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 5"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 5
    assert helper_harness.recorded_args() == [
        wrapped_command_failure_log_shell_args("pod", "demo-pod", "demo-ns", 5)
    ]
