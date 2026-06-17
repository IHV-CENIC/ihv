"""Regression tests for shared Kubernetes image-build shell helpers."""

from __future__ import annotations

from pathlib import Path

from shell_script_test_support import run_shell


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SH = REPO_ROOT / "scripts" / "k8s_image_build_common.sh"


def test_k8s_image_build_common_sanitizes_tags_and_job_names() -> None:
    """Normalize registry tags and Kubernetes names through the shared helper."""

    proc = run_shell(
        f"set -euo pipefail\n"
        f"source '{COMMON_SH}'\n"
        "k8s_image_sanitize_tag 'feature/foo:bar @baz!'\n"
        "printf '\\n'\n"
        "k8s_image_sanitize_k8s_name 'Build_IHV.Map:Tag'\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "feature-foo-bar--baz",
        "build-ihv-map-tag",
    ]


def test_k8s_image_build_common_reports_missing_required_command() -> None:
    """Emit the shared missing-command error with the builder exit code."""

    proc = run_shell(
        f"set -euo pipefail\n"
        f"source '{COMMON_SH}'\n"
        "k8s_image_require_cmd definitely-missing-ihv-tool\n"
    )

    assert proc.returncode == 2
    assert "Missing required command: definitely-missing-ihv-tool" in proc.stderr
