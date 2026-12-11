"""Regression tests for wait modes in the shared Kubernetes Job library."""

from __future__ import annotations

from pathlib import Path

from tests.support.shell_script_test_support import (
    copy_executable,
    run_shell,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
KUBERNETES_MANIFEST_JOBS_SH = REPO_ROOT / "k8s" / "jobs" / "kubernetes_manifest_jobs.sh"


def test_wait_for_k8s_job_completion_accepts_skip_mode() -> None:
    """Keep the shared wait helper's skip mode as a no-op success path."""
    proc = run_shell(
        f"set -euo pipefail\nsource '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "wait_for_k8s_job_completion demo-job demo-ns skip\n"
        "printf 'ok\\n'\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ok"


def test_wait_for_k8s_job_completion_uses_the_waiter_beside_the_library(
    tmp_path: Path,
) -> None:
    """Resolve the Job waiter from the library's own folder, whatever the caller sets."""
    jobs_dir = tmp_path / "k8s" / "jobs"
    jobs_dir.mkdir(parents=True)
    library = jobs_dir / "kubernetes_manifest_jobs.sh"
    copy_executable(KUBERNETES_MANIFEST_JOBS_SH, library)
    write_executable(
        jobs_dir / "wait_job.sh",
        '#!/usr/bin/env bash\nset -euo pipefail\nprintf \'%s %s\\n\' "$1" "$2"\n',
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{library}'\n"
        "SPLAT_ROOT=/nonexistent\n"
        "wait_for_k8s_job_completion demo-job demo-ns required\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "demo-job demo-ns"


def test_wait_for_k8s_job_completion_rejects_removed_fallback_mode() -> None:
    """Reject the removed fallback wait mode instead of silently accepting it."""
    proc = run_shell(
        f"set -euo pipefail\nsource '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "wait_for_k8s_job_completion demo-job demo-ns fallback\n"
    )

    assert proc.returncode == 2
    assert "unsupported wait mode 'fallback'" in proc.stderr
