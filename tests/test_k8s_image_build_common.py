"""Regression tests for shared Kubernetes image-build shell helpers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import run_shell


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SH = REPO_ROOT / "scripts" / "k8s_image_build_common.sh"
SPLAT_IMAGE_BUILDER = REPO_ROOT / "splat" / "images" / "build_images_in_k8s.sh"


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


def test_k8s_image_build_common_reports_missing_required_environment() -> None:
    """Emit the same builder exit code when a required environment value is empty."""

    proc = run_shell(
        f"set -euo pipefail\n"
        f"source '{COMMON_SH}'\n"
        "unset IHV_REQUIRED_IMAGE_BUILD_VALUE\n"
        "k8s_image_require_env IHV_REQUIRED_IMAGE_BUILD_VALUE\n"
    )

    assert proc.returncode == 2
    assert "Missing required env var: IHV_REQUIRED_IMAGE_BUILD_VALUE" in proc.stderr


def test_splat_image_builder_uses_shared_validation_and_sanitizers() -> None:
    """Keep the splat image builder on the established direct helper owner."""

    source = SPLAT_IMAGE_BUILDER.read_text(encoding="utf-8")

    assert 'source "${image_build_common_sh}"' in source
    assert "k8s_image_require_env K8S_NAMESPACE" in source
    assert "k8s_image_require_env REGISTRY_REPO" in source
    assert "k8s_image_sanitize_tag" in source
    assert "k8s_image_sanitize_k8s_name" in source
    assert "\nrequire() {" not in source
    assert "\nsanitize_k8s_name() {" not in source
    assert "\nsanitize_tag() {" not in source


def test_splat_image_builder_preserves_required_environment_failure() -> None:
    """Fail before build setup when the shared environment validator rejects an input."""

    env = os.environ.copy()
    env.pop("K8S_NAMESPACE", None)
    env.pop("REGISTRY_REPO", None)
    proc = subprocess.run(
        ["bash", str(SPLAT_IMAGE_BUILDER)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 2
    assert "Missing required env var: K8S_NAMESPACE" in proc.stderr
