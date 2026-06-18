"""Regression coverage for the Kubernetes failure-log wrapper script."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import (
    read_lines,
    write_arg_logger_executable,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wrap_k8s_job_with_logging_targets_explicit_workload(tmp_path: Path) -> None:
    """Persist logs for an explicitly configured workload resource on command failure."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    alert_log = tmp_path / "alert.log"
    alert_helper = tmp_path / "alert-helper.py"
    helper_log = tmp_path / "helper.log"
    helper = tmp_path / "persist-helper.sh"

    write_executable(
        alert_helper,
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "from pathlib import Path\n"
        'Path(os.environ["ALERT_LOG"]).write_text(\n'
        '    " ".join(sys.argv[1:]) + "\\n", encoding="utf-8"\n'
        ")\n",
    )
    write_arg_logger_executable(helper, "HELPER_LOG")

    env = os.environ.copy()
    env.update(
        {
            "ALERT_LOG": str(alert_log),
            "FAILURE_ALERT_HELPER": str(alert_helper),
            "HELPER_LOG": str(helper_log),
            "K8S_NAMESPACE": "demo-ns",
            "PERSIST_K8S_LOGS_HELPER": str(helper),
            "RESOURCE_NAME": "demo-sts",
            "RESOURCE_TYPE": "statefulset",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 7"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 7
    assert read_lines(helper_log) == [
        "statefulset demo-sts demo-ns "
        "--reason wrapped command failed with exit code 7 --tail 2000"
    ]
    assert read_lines(alert_log) == [
        "statefulset demo-sts demo-ns --reason wrapped command failed with exit code 7 "
        "--exit-code 7"
    ]


def test_wrap_k8s_job_with_logging_uses_current_job_when_available(
    tmp_path: Path,
) -> None:
    """Resolve the owning Job from the running pod when no explicit target is set."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    helper_log = tmp_path / "helper.log"
    helper = tmp_path / "persist-helper.sh"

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
    write_arg_logger_executable(helper, "HELPER_LOG")

    env = os.environ.copy()
    env.update(
        {
            "HELPER_LOG": str(helper_log),
            "K8S_NAMESPACE": "demo-ns",
            "PERSIST_K8S_LOGS_HELPER": str(helper),
            "POD_NAME": "demo-pod",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 9"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 9
    assert read_lines(helper_log) == [
        "job demo-job demo-ns --reason wrapped command failed with exit code 9 --tail 2000"
    ]


def test_wrap_k8s_job_with_logging_ignores_removed_job_name_alias(
    tmp_path: Path,
) -> None:
    """Do not treat JOB_NAME as a compatibility alias for RESOURCE_NAME."""
    wrapper = REPO_ROOT / "scripts" / "wrap_k8s_job_with_logging.sh"
    helper_log = tmp_path / "helper.log"
    helper = tmp_path / "persist-helper.sh"

    write_arg_logger_executable(helper, "HELPER_LOG")

    env = os.environ.copy()
    env.update(
        {
            "HELPER_LOG": str(helper_log),
            "K8S_NAMESPACE": "demo-ns",
            "JOB_NAME": "removed-alias",
            "PERSIST_K8S_LOGS_HELPER": str(helper),
            "POD_NAME": "demo-pod",
            "PATH": env.get("PATH", ""),
        }
    )

    proc = subprocess.run(
        ["bash", str(wrapper), "bash", "-lc", "exit 5"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 5
    assert read_lines(helper_log) == [
        "pod demo-pod demo-ns --reason wrapped command failed with exit code 5 --tail 2000"
    ]
