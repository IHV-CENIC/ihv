"""Regression tests for the splat GPU preflight shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

from shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
GPU_PREFLIGHT_SH = REPO_ROOT / "splat" / "scripts" / "scene_gpu_preflight.sh"


def test_print_gpu_preflight_job_diagnostics_respects_log_flag(tmp_path: Path) -> None:
    """Emit logs only when the caller asks for the full GPU preflight diagnostics set."""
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
        f"set -euo pipefail\nsource '{GPU_PREFLIGHT_SH}'\n"
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 1\n"
        "print_gpu_preflight_job_diagnostics demo-job demo-ns 0\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n demo-ns describe job demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
        "-n demo-ns describe job demo-job",
    ]


def test_wait_for_gpu_preflight_job_completion_reports_failure_diagnostics(
    tmp_path: Path,
) -> None:
    """On Job failure, poll once then emit both describe and log diagnostics."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n"
        "if [[ \"$*\" == *\"jsonpath={.status.succeeded}\"* ]]; then\n"
        "  printf '0'\n"
        "elif [[ \"$*\" == *\"jsonpath={.status.failed}\"* ]]; then\n"
        "  printf '1'\n"
        "fi\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{GPU_PREFLIGHT_SH}'\n"
        "wait_for_gpu_preflight_job_completion demo-job demo-ns\n",
        env,
    )

    assert proc.returncode == 1
    assert "GPU preflight failed: demo-job" in proc.stderr
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n demo-ns get job demo-job -o jsonpath={.status.succeeded}",
        "-n demo-ns get job demo-job -o jsonpath={.status.failed}",
        "-n demo-ns describe job demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=80 --timestamps",
    ]
