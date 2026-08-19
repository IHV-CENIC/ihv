"""Regression tests for the direct Splat Kubernetes manifest/Job owner."""

from __future__ import annotations

import os
from pathlib import Path

from shell_script_test_support import (
    read_lines,
    run_shell,
    write_arg_logger_executable,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
SCENE_IDENTITY_SH = REPO_ROOT / "splat" / "scripts" / "scene_identity.sh"
MANIFEST_RENDERING_SH = REPO_ROOT / "splat" / "scripts" / "manifest_rendering.sh"
KUBERNETES_MANIFEST_JOBS_SH = REPO_ROOT / "splat" / "scripts" / "kubernetes_manifest_jobs.sh"


def test_kaniko_renderer_injects_the_shared_git_clone_image(tmp_path: Path) -> None:
    """Resolve the shared helper-image value before a build manifest is applied."""

    template_path = tmp_path / "build.yaml"
    template_path.write_text(
        "kind: Pod\nspec:\n  initContainers:\n    - image: __K8S_GIT_CLONE_IMAGE__\n",
        encoding="utf-8",
    )
    proc = run_shell(
        f"set -euo pipefail\nsource '{MANIFEST_RENDERING_SH}'\n"
        "export K8S_GIT_CLONE_IMAGE=git-clone:stable\n"
        f"render_kaniko_job_template '{template_path}' build-job result:tag Dockerfile\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert "image: git-clone:stable" in proc.stdout
    assert "__K8S_GIT_CLONE_IMAGE__" not in proc.stdout


def test_apply_file_configmap_creates_and_server_side_applies_yaml(tmp_path: Path) -> None:
    """Avoid last-applied annotations that duplicate large binary ConfigMap values."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_log = tmp_path / "payload.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'if [[ "$3" == "create" ]]; then\n'
        "  printf 'kind: ConfigMap\\nmetadata:\\n  name: test\\n'\n"
        "else\n"
        '  cat >"$PAYLOAD_LOG"\n'
        "fi\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
            "PAYLOAD_LOG": str(payload_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "apply_file_configmap demo-ns demo-cm --from-file=context.tgz=/tmp/archive.tgz\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert sorted(read_lines(kubectl_log)) == sorted(
        [
            "-n demo-ns create configmap demo-cm "
            "--from-file=context.tgz=/tmp/archive.tgz --dry-run=client -o yaml",
            "-n demo-ns apply --server-side --force-conflicts -f -",
        ]
    )
    assert "kind: ConfigMap" in payload_log.read_text(encoding="utf-8")


def test_delete_k8s_job_if_present_uses_ignore_not_found(tmp_path: Path) -> None:
    """Delete rerun Jobs idempotently with the shared ignore-not-found wrapper."""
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
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        "delete_k8s_job_if_present demo-ns rerun-job\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(kubectl_log) == [
        "-n demo-ns delete job rerun-job --ignore-not-found",
    ]


def test_apply_rendered_k8s_manifest_renders_template_before_apply(tmp_path: Path) -> None:
    """Render a template to a temp manifest, apply it once, and clean up afterward."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_log = tmp_path / "payload.log"
    template_path = tmp_path / "example.yaml"
    template_path.write_text(
        "kind: ConfigMap\nmetadata:\n  name: __NAME__\n",
        encoding="utf-8",
    )

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'cat "$5" >"$PAYLOAD_LOG"\n',
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
            "PAYLOAD_LOG": str(payload_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{SCENE_IDENTITY_SH}'\n"
        f"source '{MANIFEST_RENDERING_SH}'\n"
        f"source '{KUBERNETES_MANIFEST_JOBS_SH}'\n"
        f"apply_rendered_k8s_manifest '{template_path}' demo-ns NAME rendered-cm\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    lines = read_lines(kubectl_log)
    assert len(lines) == 1
    assert lines[0].startswith("-n demo-ns apply -f ")
    assert lines[0].endswith("/example.yaml")

    payload = payload_log.read_text(encoding="utf-8")
    assert "name: rendered-cm" in payload
    assert "__NAME__" not in payload
