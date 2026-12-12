"""Protect archive-backed native image manifests and temporary renderer settings."""

from pathlib import Path
import shlex

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import run_shell


ROOT = Path(__file__).resolve().parents[3]
COMMON = ROOT / "k8s/images/k8s_image_build_common.sh"
SETTINGS = """
REGISTRY_SECRET_NAME=registry-credentials
S3_SECRET_NAME=context-credentials
S3_CONTEXT_BUCKET=build-contexts
S3_CONTEXT_KEY=archives/context.tgz
KANIKO_REGISTRY_MIRROR=mirror.invalid
KANIKO_IMAGE_DOWNLOAD_RETRY=4
IMAGE_ARCHIVE_PUBLISHER_IMAGE=registry.invalid/archive-publisher:fixture
"""


@pytest.mark.parametrize("copies", [None, "3"])
def test_archive_job_preserves_context_credentials_resources_and_publisher(copies):
    """Render the real template with isolated archive staging and inherited build limits."""
    script = (
        "set -euo pipefail\n"
        f"source {shlex.quote(str(ROOT / 'k8s/images/k8s_runtime_images.sh'))}\n"
        f"source {shlex.quote(str(ROOT / 'k8s/jobs/manifest_rendering.sh'))}\n"
        f"source {shlex.quote(str(COMMON))}\n"
        + SETTINGS
        + "export GIT_CLONE_URL=https://unused.invalid/source GIT_CLONE_REF=unused\n"
        + "export IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY=64Gi\n"
        + (
            "unset IMAGE_PUBLISH_PARALLEL_COPIES\n"
            if copies is None
            else f"export IMAGE_PUBLISH_PARALLEL_COPIES={copies}\n"
        )
        + "k8s_image_render_archive_job "
        + shlex.quote(str(ROOT / "splat/k8s/jobs/build-train-image.job.yaml"))
        + " archive-proof registry.invalid/application:fixture /workspace/app/Dockerfile\n"
    )
    result = run_shell(script)
    assert result.returncode == 0, result.stderr
    manifest = yaml.safe_load(result.stdout)
    assert manifest["metadata"]["name"] == "archive-proof"
    spec = pod_spec_of(manifest)
    init = {item["name"]: item for item in spec["initContainers"]}
    containers = {item["name"]: item for item in spec["containers"]}
    context = {item["name"]: item for item in init["fetch-context"]["env"]}
    assert context["S3_CONTEXT_BUCKET"]["value"] == "build-contexts"
    assert context["S3_CONTEXT_KEY"]["value"] == "archives/context.tgz"
    assert context["AWS_SECRET_ACCESS_KEY"]["valueFrom"]["secretKeyRef"] == {
        "name": "context-credentials",
        "key": "AWS_SECRET_ACCESS_KEY",
    }
    assert {item["name"]: item for item in spec["volumes"]}["image-tar"] == {
        "name": "image-tar",
        "emptyDir": {},
    }
    assert "https://unused.invalid/source" not in result.stdout
    assert "/image-tar/archive-proof/image.tar" in result.stdout
    kaniko = init["kaniko-build"]
    assert "--context=/workspace" in kaniko["args"]
    assert "--dockerfile=/workspace/app/Dockerfile" in kaniko["args"]
    assert kaniko["resources"]["requests"] == kaniko["resources"]["limits"]
    assert kaniko["resources"]["requests"]["memory"] == "64Gi"
    publisher = containers["image-publish"]
    assert publisher["image"] == "registry.invalid/archive-publisher:fixture"
    assert {item["name"]: item for item in publisher["env"]}["IMAGE_PUBLISH_PARALLEL_COPIES"][
        "value"
    ] == (copies or "1")


def test_archive_renderer_propagates_failure_without_leaking_settings():
    """Keep renderer failures visible and restore the caller's Git and context settings."""
    result = run_shell(
        "set -u\n"
        f"source {shlex.quote(str(COMMON))}\n"
        + SETTINGS
        + "GIT_CLONE_URL=original-source\nKANIKO_CONTEXT=original-context\n"
        + "render_kaniko_job_template() { return 23; }\n"
        + "k8s_image_render_archive_job fixture job image Dockerfile\n"
        + 'status=$?\nprintf "%s %s %s\\n" "$status" "$GIT_CLONE_URL" "$KANIKO_CONTEXT"\n'
        + 'exit "$status"\n'
    )
    assert result.returncode == 23, result.stderr
    assert result.stdout == "23 original-source original-context\n"
