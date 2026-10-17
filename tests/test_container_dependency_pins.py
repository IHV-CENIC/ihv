"""Regression coverage for reviewed third-party container dependency versions."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("relative_path", "expected_fragments"),
    [
        (
            "mcp/Dockerfile.gpu",
            (
                "nvidia/cuda:12.9.1-cudnn-runtime-ubuntu24.04",
                "pip==26.2.1",
                "onnxruntime-gpu==1.29.0",
            ),
        ),
        ("mcp/Dockerfile.combined", ("qdrant/qdrant:v1.19.0",)),
        (
            "mcp/k8s/qdrant.yaml",
            ("qdrant/qdrant:v1.19.0", "memory: 2Gi"),
        ),
        (
            "splat/images/colmap-runner/Dockerfile",
            (
                "colmap/colmap:20260427.6785@sha256:187ca5ec98e55ed8fbec5f43f9d8f78b7a322b3b7413356634191f7a43c1efcf",
                "AWS_CLI_VERSION=2.36.25",
                "AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8",
                "AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168",
                "pyyaml==6.0.3",
            ),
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
                "AWS_CLI_VERSION=2.36.25",
                "AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8",
                "AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168",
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
            "k8s/k8s_runtime_images.sh",
            (
                "curlimages/curl:8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13",
                "alpine/git:2.54.0@sha256:a299a963fbe31628ab481ca42907bcf0691d004f86734c02638abdf513691d42",
            ),
        ),
        (
            "yolo/k8s/sam3-mirror-job.yaml",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
                "huggingface-hub==1.28.0",
                "public.ecr.aws/aws-cli/aws-cli:2.36.25@"
                "sha256:d5b61bcb558149739b6d17410bdff21ec66518f3c921f0b8fc8ffa725f3f1b00",
            ),
        ),
        ("splat/scripts/kubectl_runtime.sh", ("v1.34.10",)),
        ("splat/configs/scene.yaml", ("alpine/k8s:1.34.9",)),
        (
            "k8s/images/Dockerfile.image-archive-publisher",
            (
                "quay.io/skopeo/stable:v1.22.2-immutable@sha256:4a16d57b37617a04b3d643079a477a2848efe892dffcdf0ce56df4262b65f810",
            ),
        ),
        ("k8s/push_image_from_pod.sh", ("alpine/k8s:1.34.9",)),
        ("splat/scripts/submit_scene_rendering.sh", ("alpine/k8s:1.34.9",)),
        ("notebooks/README.md", ("--version=4.4.1",)),
        (
            "notebooks/k8s/build-yolo-jupyterhub.job.yaml",
            (
                "alpine:3.24",
                "gcr.io/kaniko-project/executor:v1.24.0-slim",
                "ihv-image-archive-publisher@sha256:dc76ab8fc0fce33431476a1b431e1456f6b153758f50ae019a61fa91659a8707",
            ),
        ),
        (
            "mcp/k8s/build-mcp-image.kaniko.job.yaml",
            (
                "public.ecr.aws/aws-cli/aws-cli:2.36.25",
                "alpine:3.24",
                "__KANIKO_IMAGE__",
            ),
        ),
        (
            "k8s/k8s_runtime_images.sh",
            ("gcr.io/kaniko-project/executor:v1.24.0-slim",),
        ),
        (
            "mcp/scripts/build_mcp_image_in_k8s.sh",
            ('source "${root}/k8s/k8s_runtime_images.sh"',),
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
            "splat/k8s/jobs/debug/debug-pvc.pod.yaml",
            (
                "ubuntu:26.04@sha256:678c6550cc43645e08669028bc177f50be4e7c5b8cca677067b1914d4afc7a03",
            ),
        ),
        ("ingestion/kubernetes_rclone_container.py", ("rclone/rclone:1.75.0",)),
        (
            "sensors/k8s/Dockerfile.collectors",
            (
                "python:3.14.7-alpine3.24@"
                "sha256:05b2b8b732ecd268fee8727a369f936f022d1321b59befd13c30ede22769dcdc",
            ),
        ),
        (
            "sage/ihv_chirpstack_forwarder/Dockerfile",
            (
                "python:3.14.7-alpine3.24@"
                "sha256:05b2b8b732ecd268fee8727a369f936f022d1321b59befd13c30ede22769dcdc",
            ),
        ),
        (
            "yolo/k8s/cvat-sam3-shim.yaml",
            ("amazon/aws-cli:2.36.25", "busybox:1.37.0"),
        ),
        ("k8s/apply_restart_failure_logging_manifests.sh", ("mcp/k8s/mcp-gpu.yaml",)),
        (
            "ingestion/direct_odm_batch_process_job.py",
            ("opendronemap/odm:3.6.2",),
        ),
        ("map/k8s/scaleodm-direct-odm-job.yaml", ("opendronemap/odm:3.6.2-gpu",)),
        ("yolo/k8s/i360-two-stream-transcode.yaml", ("jrottenberg/ffmpeg:8.1-alpine",)),
        (
            "map/k8s/Dockerfile.frontend",
            (
                "node:26.7.0-alpine3.24@sha256:aadf416b2cdce311a8811ba3f0608a61b77dbf997500e2eafe781b51f6a0b019",
                "NPM_VERSION=12.0.2",
                "nginxinc/nginx-unprivileged:1.30.4-alpine3.24@sha256:44e36330f74d4f3a1d4e222acca9e23b401fb87811a7597024502bb759c4dd49",
            ),
        ),
        (
            "map/k8s/Dockerfile.better-auth",
            (
                "node:26.7.0-alpine3.24@sha256:aadf416b2cdce311a8811ba3f0608a61b77dbf997500e2eafe781b51f6a0b019",
                "NPM_VERSION=12.0.2",
            ),
        ),
        (
            "map/k8s/Dockerfile.field-capture-stt",
            (
                "pytorch/pytorch:2.13.0-cuda12.6-cudnn9-runtime@sha256:6acf597eeb8e376a96580dde4952f37cc017fef732bb40bfc73f28f25e3f64b4",
                "huggingface-hub==1.28.0",
                "nemo_toolkit[asr]==3.0.0",
                "peft==0.20.0",
            ),
        ),
        (
            "mcp/Dockerfile",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
            ),
        ),
        (
            "mcp/Dockerfile.sort-unsorted",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
                "AWS_CLI_VERSION=2.36.25",
                "AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8",
                "AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168",
                "EXIFTOOL_VERSION=13.59",
                "EXIFTOOL_SHA256=668ea3acececb7235fbd0f4900e72d5f12c9b07e5c778fd36cb1e9b5828fd65a",
                "RCLONE_RELEASE=1.75.0",
                "RCLONE_AMD64_SHA256=aa2804e08f48250e71009c727124b6341cd0288465804a9a09d14663cabafbaa",
                "RCLONE_ARM64_SHA256=d0ad88ba4c8e285b7c9efa591e0ab643280a91741e13c27f3a9c0957ccfa5203",
            ),
        ),
        (
            "ingestion/dagster/k8s/Dockerfile.dagster",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
                "AWS_CLI_VERSION=2.36.25",
                "AWS_CLI_X86_64_SHA256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8",
                "AWS_CLI_AARCH64_SHA256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168",
                "EXIFTOOL_VERSION=13.59",
                "EXIFTOOL_SHA256=668ea3acececb7235fbd0f4900e72d5f12c9b07e5c778fd36cb1e9b5828fd65a",
            ),
        ),
        (
            "map/k8s/postgis-pgstac.yaml",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
            ),
        ),
        (
            "map/docker-compose.yml",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
            ),
        ),
        (
            "storage/k8s/notebook-cephfs-transfer-pod.yaml",
            (
                "python:3.14.7-slim-trixie@"
                "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4",
            ),
        ),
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
        "k8s/push_image_from_pod.sh",
        "splat/scripts/submit_scene_rendering.sh",
        "splat/configs/scene.yaml",
    )

    for relative_path in paths:
        source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")
        assert "qdrant/qdrant:latest" not in source
        assert "nerfstudio-project/nerfstudio:latest" not in source
        assert "bitnami/kubectl:latest" not in source


def test_python_dependency_roots_match_the_reviewed_stable_floors() -> None:
    """Keep root dependency upgrades and upstream compatibility holds explicit."""

    development = (REPOSITORY_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    runtime = (REPOSITORY_ROOT / "requirements.txt").read_text(encoding="utf-8")
    dagster = (REPOSITORY_ROOT / "requirements-dagster.txt").read_text(encoding="utf-8")

    assert "mypy>=2.3.1" in development
    assert "types-psycopg2>=2.9.21.20260724" in development
    assert "httpx2>=2.12.0" in development
    assert "portalocker <4" in runtime
    assert "MCP SDK <2" in runtime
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
