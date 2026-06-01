"""Regression tests for shared job failure-logging shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

from shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
HELPER_SH = REPO_ROOT / "scripts" / "job_failure_logging_common.sh"


def test_print_k8s_job_failure_diagnostics_honors_pods_and_logs_flags(
    tmp_path: Path,
) -> None:
    """Emit only the requested job triage commands for each caller shape."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{HELPER_SH}'\n"
        "print_k8s_job_failure_diagnostics demo-job demo-ns 1 1\n"
        "print_k8s_job_failure_diagnostics demo-job demo-ns 1 0\n"
        "print_k8s_job_failure_diagnostics demo-job demo-ns 0 1\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n demo-ns describe job/demo-job",
        "-n demo-ns get pods -l job-name=demo-job -o wide",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=2000",
        "-n demo-ns describe job/demo-job",
        "-n demo-ns get pods -l job-name=demo-job -o wide",
        "-n demo-ns describe job/demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=2000",
    ]


def test_require_cmd_reports_missing_command(tmp_path: Path) -> None:
    """Return nonzero and emit one stable error when a local CLI dependency is absent."""
    env = os.environ.copy()
    env["PATH"] = "/usr/bin:/bin"

    proc = run_shell(
        f"set -euo pipefail\nsource '{HELPER_SH}'\n"
        "require_cmd sh\n"
        "require_cmd definitely_missing_command\n",
        env,
    )

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert proc.stderr.strip() == "Missing required command: definitely_missing_command"
