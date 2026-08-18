"""Regression coverage for reviewed third-party container dependency versions."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("relative_path", "expected_fragments"),
    [
        ("mcp/Dockerfile.gpu", ("onnxruntime-gpu==1.29.0",)),
        ("mcp/Dockerfile.combined", ("qdrant/qdrant:v1.19.0",)),
        (
            "mcp/k8s/qdrant.yaml",
            ("qdrant/qdrant:v1.19.0", "memory: 9830Mi"),
        ),
        ("splat/images/colmap-runner/Dockerfile", ("pyyaml==6.0.3",)),
        (
            "splat/images/splat-trainer/Dockerfile",
            (
                "PIP_VERSION=26.2.1",
                "SETUPTOOLS_VERSION=80.10.2",
                "WHEEL_VERSION=0.48.0",
                "pyyaml==6.0.3",
            ),
        ),
        (
            "yolo/k8s/sam3-mirror-job.yaml",
            ("awscli==1.46.0", "huggingface-hub==1.27.0"),
        ),
        ("splat/scripts/kubectl_runtime.sh", ("v1.34.10",)),
        ("splat/configs/scene.yaml", ("alpine/k8s:1.34.9",)),
        ("scripts/push_image_from_pod.sh", ("alpine/k8s:1.34.9",)),
        ("splat/scripts/submit_scene_rendering.sh", ("alpine/k8s:1.34.9",)),
        ("notebooks/README.md", ("--version=4.4.1",)),
    ],
)
def test_container_dependencies_use_reviewed_stable_versions(
    relative_path: str,
    expected_fragments: tuple[str, ...],
) -> None:
    """Keep non-manifest package installs and helper images reproducible."""

    source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")

    for fragment in expected_fragments:
        assert fragment in source


def test_third_party_runtime_images_do_not_use_unreviewed_latest_tags() -> None:
    """Retain rolling tags only for first-party images published by this repository."""

    paths = (
        "mcp/Dockerfile.combined",
        "mcp/k8s/qdrant.yaml",
        "notebooks/Dockerfile.nerfstudio-jupyterhub",
        "notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml",
        "splat/scripts/submit_nerfstudio_job.sh",
        "splat/scripts/submit_nerfstudio_viewer_job.sh",
        "splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml",
        "scripts/push_image_from_pod.sh",
        "splat/scripts/submit_scene_rendering.sh",
        "splat/configs/scene.yaml",
    )

    for relative_path in paths:
        source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")
        assert "qdrant/qdrant:latest" not in source
        assert "nerfstudio-project/nerfstudio:latest" not in source
        assert "bitnami/kubectl:latest" not in source


def test_make_discovers_every_nested_dockerfile() -> None:
    """Ensure the Hadolint pathspec reaches real nested Dockerfiles, not empty stdin."""

    result = subprocess.run(
        [
            "git",
            "ls-files",
            "--",
            ":(glob)**/Dockerfile*",
            ":(exclude,glob)**/*.dockerignore",
            ":(exclude,glob)**/Dockerfile*.patch",
        ],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    paths = set(result.stdout.splitlines())

    assert len(paths) == 20
    assert "mcp/Dockerfile" in paths
    assert "notebooks/Dockerfile.yolo-jupyterhub" in paths
    assert "map/k8s/Dockerfile.frontend.dockerignore" not in paths
    assert "splat/images/splat-trainer/Dockerfile.patch" not in paths
