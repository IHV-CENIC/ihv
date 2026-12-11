"""Freeze build helper images and exercise tenant choices through the shared renderer."""

import json
import os
from pathlib import Path
import subprocess

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of


ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = json.loads(
    (ROOT / "tests/fixtures/splat-image-build-helper-images.json").read_text()
)
HELPERS = {
    "fetch-context": "K8S_AWS_CLI_IMAGE",
    "extract-context": "K8S_BUILD_TOOLS_IMAGE",
    "stage-context": "K8S_BUILD_TOOLS_IMAGE",
    "prepare-image-tar": "K8S_BUILD_TOOLS_IMAGE",
}


@pytest.mark.parametrize("kind", ["colmap", "train"])
@pytest.mark.parametrize("tenant", [None, "alpha", "beta"])
def test_build_helper_defaults_and_tenant_choices(kind, tenant):
    """Keep all images at their original defaults and bind independent tenant selections."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("IMAGE_BUILD_RESOURCE_", "K8S_"))
        and k not in {"KANIKO_IMAGE", "IMAGE_ARCHIVE_PUBLISHER_IMAGE"}
    }
    overrides = (
        {
            key: f"registry.example/{tenant}/{name}:custom"
            for key, name in [
                ("K8S_AWS_CLI_IMAGE", "aws-cli"),
                ("K8S_BUILD_TOOLS_IMAGE", "build-tools"),
            ]
        }
        if tenant
        else {}
    )
    env.update(overrides)
    result = subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail\nsource "$1/k8s/images/k8s_runtime_images.sh"\n'
            'source "$1/k8s/jobs/manifest_rendering.sh"\n'
            'export IMAGE_ARCHIVE_PUBLISHER_IMAGE="$(image_archive_publisher_default_image)"\n'
            'render_kaniko_job_template "$1/splat/k8s/jobs/build-$2-image.job.yaml" '
            "helper-proof result:tag Dockerfile\n",
            "render",
            str(ROOT),
            kind,
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    spec = pod_spec_of(yaml.safe_load(result.stdout))
    actual = {
        c["name"]: c["image"]
        for group in ["initContainers", "containers"]
        for c in spec[group]
    }
    expected = DEFAULTS[kind].copy()
    if tenant:
        expected.update(
            (name, overrides[key]) for name, key in HELPERS.items() if name in expected
        )
    assert actual == expected
