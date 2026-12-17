"""Regression coverage for reviewed third-party container dependency versions."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


# Image references follow the rules in tests/dev/test_image_pins.py, so this list holds only
# package, tool, and chart versions and the build placeholders that a launcher fills.
@pytest.mark.parametrize(
    ("relative_path", "expected_fragments"),
    [
        (
            "splat/images/colmap-runner/Dockerfile",
            ("pyyaml==6.0.3", "numpy==2.5.5", "pillow==13.0.0"),
        ),
        (
            "splat/images/splat-trainer/Dockerfile",
            (
                "NERFSTUDIO_GIT_REF=6b60855003011b2ca23c2fe3f8e2ca6314c69924",
                "TORCH_VERSION=2.1.2+cu118",
                "TORCHVISION_VERSION=0.16.2+cu118",
                "NUMPY_VERSION=1.26.4",
                "PIP_VERSION=26.2.1",
                "SETUPTOOLS_VERSION=84.0.0",
                "WHEEL_VERSION=0.48.0",
                '"opencv-python==4.10.0.84"',
                '"opencv-python-headless==4.10.0.84"',
                "pyyaml==6.0.3",
            ),
        ),
        (
            "splat/k8s/jobs/train-3dgs.job.yaml",
            ("setuptools==84.0.0",),
        ),
        (
            "vision/k8s/sam3-mirror-job.yaml",
            (
                "huggingface-hub==2.6.0",
                # Pin facebook/sam3 to its November 20, 2025 commit, not to main.
                "value: 3c879f39826c281e95690f02c7821c4de09afae7",
            ),
        ),
        ("k8s/runtime/kubectl_runtime.sh", ("v1.34.10",)),
        (
            "notebooks/scripts/deploy_jupyterhub.sh",
            ('CHART_VERSION="4.5.0"', '--version "${CHART_VERSION}"'),
        ),
        ("k8s/jobs/build-support-image.job.yaml", ("__KANIKO_IMAGE__",)),
        (
            "k8s/images/build_support_image_in_k8s.sh",
            ('source "${root}/k8s/images/k8s_runtime_images.sh"',),
        ),
        (
            "splat/k8s/jobs/build-colmap-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__KANIKO_IMAGE__"),
        ),
        (
            "splat/k8s/jobs/build-train-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__KANIKO_IMAGE__"),
        ),
        (
            "splat/k8s/jobs/build-runtime-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__K8S_BUILD_TOOLS_IMAGE__", "__CRANE_IMAGE__"),
        ),
        (
            "map/k8s/Dockerfile.field-capture-stt",
            ("huggingface-hub==1.28.0", "nemo_toolkit[asr]==3.0.0", "peft==0.20.0"),
        ),
    ],
)
def test_container_dependencies_use_reviewed_stable_versions(
    relative_path: str,
    expected_fragments: tuple[str, ...],
) -> None:
    """Keep package installs, tool versions, and build placeholders reproducible."""

    source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")

    for fragment in expected_fragments:
        assert fragment in source


def test_python_dependency_roots_match_the_reviewed_stable_floors() -> None:
    """Keep root dependency upgrades and upstream compatibility holds explicit."""

    development = (REPOSITORY_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    dagster = (REPOSITORY_ROOT / "requirements-dagster.txt").read_text(encoding="utf-8")

    assert "mypy>=2.3.1" in development
    assert "types-psycopg2>=2.9.21.20260724" in development
    assert "httpx2>=2.12.0" in development
    assert "coloredlogs <=14" in dagster
    assert "grpcio-health-checking <1.82" in dagster
    assert "Protobuf <7" in dagster


def test_superseded_helper_image_versions_are_absent() -> None:
    """Prevent reviewed build and storage helpers from drifting back to stale tags."""

    superseded_versions = (
        "skopeo/stable:v1." + "21.0",
        "skopeo/stable:v1." + "14.0",
        "executor:v1." + "23.2-slim",
        "alpine:3." + "19",
        "alpine:3." + "20",
        "aws-cli:" + "2.15.57",
        "aws-cli:" + "2.17.16",
        "rclone/rclone:" + "1.69",
        "ihv-k8s-" + "restart-tools",
        "python:3.12-" + "alpine",
        "python:3.12.13-" + "alpine3.24",
        "opendronemap/odm:3." + "5.6",
        "opendronemap/odm:" + "gpu",
        "jrottenberg/ffmpeg:7." + "1-alpine",
        "kubernetesui/dashboard:v2." + "7.0",
        "node:22-" + "alpine",
        "python:3.12-" + "slim",
        "python:3.13-" + "slim",
        "python:3.11-" + "slim",
        "nvidia/cuda:12.3.2-" + "cudnn9-runtime-ubuntu22.04",
        "moby/" + "build" + "kit:" + "rootless",
        "httpx2>=2." + "10.0",
        "httpx2>=2." + "11.0",
        "mypy>=1." + "20.2",
        "curlimages/curl:8." + "10.1",
        "alpine/git:2." + "52.0",
        "ubuntu:22." + "04",
        "nginx-unprivileged:1." + "29.4",
        "NPM_VERSION=11." + "17.0",
        "actions/checkout@" + "v4",
        "docker/" + "setup-" + "build" + "x-action@" + "v3",
        "docker/login-action@" + "v3",
        "docker/" + "build-push-action@" + "v5",
        "CHART_VERSION:-0." + "22.6",
        "node:24." + "19.0-alpine3.24",
        "python:3.12." + "14-alpine3.24",
        "python:3.12." + "14-slim-trixie",
    )

    result = subprocess.run(
        [
            "git",
            "grep",
            "-n",
            "-F",
            *(argument for version in superseded_versions for argument in ("-e", version)),
            "--",
            ".",
            ":(exclude)CHANGELOG.md",
            ":(exclude)CHANGELOG.md.bak",
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout
