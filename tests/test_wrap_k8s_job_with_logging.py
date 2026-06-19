"""Regression coverage for the Kubernetes failure-log wrapper script."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_logging_test_support import (
    setup_shell_arg_logger_harness,
    setup_wrapped_command_alert_harness,
    wrapped_command_failure_alert_args,
)
from shell_script_test_support import write_executable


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
        "statefulset demo-sts demo-ns "
        "--reason wrapped command failed with exit code 7 --tail 2000"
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

    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['-n', 'demo-ns']:\n"
        "    args = args[2:]\n"
        "if args[:3] == ['get', 'pod/demo-pod', '-o']:\n"
        "    print('demo-job')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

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
        "job demo-job demo-ns --reason wrapped command failed with exit code 9 --tail 2000"
    ]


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
        "pod demo-pod demo-ns --reason wrapped command failed with exit code 5 --tail 2000"
    ]
