"""Regression tests for wait modes in the direct Splat Kubernetes Job owner."""

from __future__ import annotations

from pathlib import Path

from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
SCENE_IDENTITY_SH = REPO_ROOT / "splat" / "scripts" / "scene_identity.sh"
KUBERNETES_MANIFEST_JOBS_SH = REPO_ROOT / "splat" / "scripts" / "kubernetes_manifest_jobs.sh"


def test_wait_for_k8s_job_completion_accepts_skip_mode() -> None:
    """Keep the shared wait helper's skip mode as a no-op success path."""
    proc = run_shell(
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "wait_for_k8s_job_completion demo-job demo-ns skip\n"
        "printf 'ok\\n'\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ok"


def test_wait_for_k8s_job_completion_uses_repo_level_wait_helper(
    tmp_path: Path,
) -> None:
    """Resolve the shared job waiter from the repo-level scripts directory."""
    splat_root = tmp_path / "splat"
    splat_scripts_dir = splat_root / "scripts"
    repo_scripts_dir = tmp_path / "k8s/jobs"
    splat_scripts_dir.mkdir(parents=True)
    repo_scripts_dir.mkdir(parents=True)

    write_executable(
        repo_scripts_dir / "wait_job.sh",
        '#!/usr/bin/env bash\nset -euo pipefail\nprintf \'%s %s\\n\' "$1" "$2"\n',
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        f"SPLAT_ROOT='{splat_root}'\n"
        f"SPLAT_SCRIPTS_DIR='{splat_scripts_dir}'\n"
        "wait_for_k8s_job_completion demo-job demo-ns required\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "demo-job demo-ns"


def test_wait_for_k8s_job_completion_rejects_removed_fallback_mode() -> None:
    """Reject the removed fallback wait mode instead of silently accepting it."""
    proc = run_shell(
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "wait_for_k8s_job_completion demo-job demo-ns fallback\n"
    )

    assert proc.returncode == 2
    assert "unsupported wait mode 'fallback'" in proc.stderr
