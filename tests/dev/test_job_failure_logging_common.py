"""Regression tests for shared job failure-logging shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

from tests.support.failure_log_kubectl_test_support import (
    write_failing_target_lookup_kubectl_fake,
)
from tests.support.shell_script_test_support import (
    read_lines,
    run_shell,
    write_arg_logger_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER_SH = REPO_ROOT / "k8s/failure_logging/job_failure_logging_common.sh"
PATH_HELPER_SH = REPO_ROOT / "k8s/failure_logging/failure_logging_path_common.sh"


def test_common_helper_owns_the_colocated_persistence_entrypoint() -> None:
    """Keep callers on the shared colocated persistence owner, not a path override."""

    source = HELPER_SH.read_text(encoding="utf-8")
    colocated_owner = (
        'failure_log_persist_helper="${job_failure_logging_dir}/persist_k8s_failure_logs.sh"'
    )

    assert colocated_owner in source
    assert "PERSIST_K8S_LOGS_HELPER" not in source


def test_failure_log_object_prefix_normalizes_path_segments() -> None:
    """Build the shared shell S3 object prefix with the canonical slug rules."""

    proc = run_shell(
        f"set -euo pipefail\nsource '{PATH_HELPER_SH}'\n"
        "failure_log_object_prefix '/demo-logs/' 'job/run' 'demo ns' "
        "'demo/name' 20260618T010203Z\n"
        "printf '\\n'\n"
        "failure_log_object_prefix '' '' '' '' ''\n"
        "printf '\\n'\n",
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "demo-logs/job-run/demo-ns/demo-name/20260618T010203Z",
        "/unknown/unknown/unknown/unknown",
    ]


def test_print_k8s_job_failure_diagnostics_honors_pods_and_logs_flags(
    tmp_path: Path,
) -> None:
    """Emit only the requested job triage commands for each caller shape."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_arg_logger_executable(fake_bin / "kubectl", "KUBECTL_LOG")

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
    assert read_lines(kubectl_log) == [
        "-n demo-ns describe job/demo-job",
        "-n demo-ns get pods -l job-name=demo-job -o wide",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=2000",
        "-n demo-ns describe job/demo-job",
        "-n demo-ns get pods -l job-name=demo-job -o wide",
        "-n demo-ns describe job/demo-job",
        "-n demo-ns logs -l job-name=demo-job --all-containers --tail=2000",
    ]


def test_target_lookup_bounds_kubectl_and_falls_back_to_the_current_pod(
    tmp_path: Path,
) -> None:
    """Bound pod-owner discovery and preserve the supplied fallback when lookup fails."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    write_failing_target_lookup_kubectl_fake(fake_bin / "kubectl")
    env = os.environ.copy()
    env.update(
        {
            "FAILURE_LOG_TARGET_REQUEST_TIMEOUT": "2s",
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "POD_NAME": "demo-pod",
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{HELPER_SH}'\n"
        "resolve_failure_log_target demo-ns pod demo-pod\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "pod\tdemo-pod\n"
    assert read_lines(kubectl_log) == [
        "--request-timeout=2s -n demo-ns get pod/demo-pod "
        "-o jsonpath={.metadata.labels.job-name}"
    ]


def test_failure_log_require_command_reports_missing_command(tmp_path: Path) -> None:
    """Keep shared command validation with the shared failure-log path owner."""
    env = os.environ.copy()
    env["PATH"] = "/usr/bin:/bin"

    proc = run_shell(
        f"set -euo pipefail\nsource '{PATH_HELPER_SH}'\nsource '{HELPER_SH}'\n"
        "failure_log_require_command sh\n"
        "if declare -F require_cmd >/dev/null; then exit 9; fi\n"
        "failure_log_require_command definitely_missing_command\n",
        env,
    )

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert proc.stderr.strip() == "Missing required command: definitely_missing_command"
