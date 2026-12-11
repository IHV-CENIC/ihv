"""Regression tests for the direct Splat Kubernetes manifest/Job owner."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import (
    read_lines,
    run_shell,
    write_arg_logger_executable,
    write_executable,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
SCENE_IDENTITY_SH = REPO_ROOT / "splat" / "scripts" / "scene_identity.sh"
MANIFEST_RENDERING_SH = REPO_ROOT / "k8s" / "jobs" / "manifest_rendering.sh"
KUBERNETES_MANIFEST_JOBS_SH = REPO_ROOT / "k8s" / "jobs" / "kubernetes_manifest_jobs.sh"
RUNTIME_IMAGES_SH = REPO_ROOT / "k8s/images/k8s_runtime_images.sh"


@pytest.mark.parametrize("template", ["build-colmap-image", "build-train-image"])
@pytest.mark.parametrize("custom_image", [None, "registry.example/tenant/executor:custom"])
def test_splat_build_templates_select_configured_executor(template, custom_image) -> None:
    """Apply an operator's executor choice to the real image-build templates."""
    env = os.environ.copy()
    env.pop("KANIKO_IMAGE", None)
    if custom_image:
        env["KANIKO_IMAGE"] = custom_image
    template_path = REPO_ROOT / "splat/k8s/jobs" / f"{template}.job.yaml"
    proc = run_shell(
        f"set -euo pipefail\nsource '{RUNTIME_IMAGES_SH}'\n"
        f"source '{MANIFEST_RENDERING_SH}'\n"
        f"render_kaniko_job_template '{template_path}' build-job result:tag Dockerfile\n",
        env,
    )
    assert proc.returncode == 0, proc.stderr
    spec = pod_spec_of(yaml.safe_load(proc.stdout))
    builder = next(c for c in spec["initContainers"] if c["name"] == "kaniko-build")
    assert builder["image"] == (custom_image or "gcr.io/kaniko-project/executor:v1.24.0-slim")


@pytest.mark.parametrize(
    "entrypoint",
    [
        "splat/images/build_images_in_k8s.sh",
        "k8s/images/build_runtime_image_in_k8s.sh",
        "k8s/images/build_support_image_in_k8s.sh",
    ],
)
@pytest.mark.parametrize("custom_image", [None, "registry.example/tenant/executor:custom"])
def test_public_builders_propagate_executor_before_cluster_apply(
    tmp_path, entrypoint, custom_image
) -> None:
    """Capture the public entrypoints' actual manifests without cluster or registry writes."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    manifest = tmp_path / "manifest.yaml"
    write_executable(
        fake_bin / "kubectl",
        f"#!{sys.executable}\n"
        "import base64, os, shutil, sys\n"
        "if 'apply' in sys.argv:\n"
        "    source = sys.argv[sys.argv.index('-f') + 1]\n"
        "    with open(os.environ['CAPTURE_MANIFEST'], 'w') as capture:\n"
        "        capture.write(sys.stdin.read() if source == '-' else open(source).read())\n"
        "    raise SystemExit(73)\n"
        "if 'get' in sys.argv and 'secret' in sys.argv:\n"
        "    value = ('https://s3.example.invalid' "
        "if 'S3_ENDPOINT_URL' in sys.argv[-1] else 'fixture')\n"
        "    print(base64.b64encode(value.encode()).decode(), end='')\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit('Unexpected kubectl call: ' + repr(sys.argv[1:]))\n",
    )
    write_executable(fake_bin / "aws", "#!/bin/sh\nexit 0\n")
    env = os.environ.copy()
    for name in (
        "KANIKO_IMAGE",
        "BUILD_CONTEXT_OUTPUT",
        "IHV_IMAGE_BUILD_SNAPSHOT",
        "IHV_IMAGE_BUILD_ROOT",
        "BUILD_CONTEXT_CONFIG_PATH",
        "SPLAT_IMAGE_BUILD_CONFIG_PATH",
        "COLMAP_IMAGE_NAME",
        "TRAIN_BASE_IMAGE_NAME",
        "TRAIN_IMAGE_NAME",
        "COLMAP_JOB_PREFIX",
        "TRAIN_BASE_JOB_PREFIX",
        "TRAIN_JOB_PREFIX",
    ):
        env.pop(name, None)
    env.update(
        PATH=f"{fake_bin}:{env['PATH']}",
        CAPTURE_MANIFEST=str(manifest),
        PYTHON_BIN=sys.executable,
        K8S_NAMESPACE="executor-test",
        REGISTRY_REPO="registry.example/test",
        S3_SECRET_NAME="test-s3",
        S3_CONTEXT_BUCKET="test-context",
        S3_CONTEXT_KEY="context.tgz",
        BUILD_CONTEXT_UPLOAD_MODE="local",
        BUILD_CONTEXT_SOURCE="s3",
        BUILD_COLMAP="1",
        BUILD_TRAIN="0",
        BUILD_TRAIN_BASE="0",
        BUILD_TRAIN_FINAL="0",
        FIELD_CAPTURE_COMPONENT="api",
        WAIT_FOR_COMPLETION="0",
        SKIP_CONTEXT_UPLOAD="1",
        TAG="qualification",
        IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_MEMORY="3Gi",
        IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY="40Gi",
        IMAGE_BUILD_RESOURCE_PUBLISH_CPU="700m",
        K8S_AWS_CLI_IMAGE="registry.example/test/aws-cli:custom",
        K8S_BUILD_TOOLS_IMAGE="registry.example/test/build-tools:custom",
    )
    if custom_image:
        env["KANIKO_IMAGE"] = custom_image
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / entrypoint)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 73, proc.stderr
    spec = pod_spec_of(yaml.safe_load(manifest.read_text()))
    builder = next(c for c in spec["initContainers"] if c["name"] == "kaniko-build")
    assert builder["image"] == (custom_image or "gcr.io/kaniko-project/executor:v1.24.0-slim")
    stages = {c["name"]: c for c in spec["initContainers"]}
    legacy = entrypoint == "k8s/images/build_support_image_in_k8s.sh"
    assert stages["fetch-context"]["image"] == (
        "public.ecr.aws/aws-cli/aws-cli:2.36.25"
        if legacy
        else "registry.example/test/aws-cli:custom"
    )
    for name in ["extract-context"] if legacy else ["extract-context", "prepare-image-tar"]:
        assert stages[name]["image"] == (
            "alpine:3.24" if legacy else "registry.example/test/build-tools:custom"
        )
    for section in ["requests", "limits"]:
        assert spec["containers"][0]["resources"][section]["cpu"] == (
            "2" if entrypoint == "k8s/images/build_support_image_in_k8s.sh" else "700m"
        )
        if entrypoint != "k8s/images/build_support_image_in_k8s.sh":
            assert builder["resources"][section]["memory"] == (
                "3Gi" if entrypoint.startswith("splat/") else "40Gi"
            )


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
