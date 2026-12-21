"""Keep the CVAT chart, server, UI, source patch, and CLI on one release.

Each ``cvat-cli`` release pins ``cvat-sdk`` to the same version.
"""

from __future__ import annotations

import re
from pathlib import Path

from vision.cvat.ui import prepare_source

from tests.support.image_pin_support import assert_pinned

REPO_ROOT = Path(__file__).resolve().parents[2]


def _one(pattern: str, path: str) -> str:
    """Return the single version that ``pattern`` captures in ``path``."""
    matches = re.findall(pattern, (REPO_ROOT / path).read_text())
    assert len(set(matches)) == 1, (path, matches)
    return matches[0]


def test_every_cvat_part_pins_the_same_release() -> None:
    """A mixed release breaks the SDK models or the UI build against the server API."""
    versions = {
        "chart": _one(
            r'CHART_VERSION="\$\{CHART_VERSION:-([0-9.]+)\}"',
            "vision/cvat/scripts/deploy_cvat.sh",
        ),
        "server": _one(
            r"FROM cvat/server:v([0-9.]+)", "vision/cvat/k8s/Dockerfile.cvat-server"
        ),
        "ui base": _one(
            r"FROM cvat/ui:v([0-9.]+)", "vision/cvat/k8s/Dockerfile.cvat-semantic-frontend"
        ),
        "ui source": _one(
            r"COPY cvat-source/cvat-([0-9.]+)/",
            "vision/cvat/k8s/Dockerfile.cvat-semantic-frontend",
        ),
        "patch source": prepare_source.CVAT_VERSION,
        "launcher cli": _one(
            r"(?m)^cvat-cli==([0-9.]+)$", "vision/cvat/semantic_launcher/requirements.txt"
        ),
        "operator cli": _one(r"(?m)^cvat-cli==([0-9.]+)$", "requirements-dev.txt"),
    }
    assert len(set(versions.values())) == 1, versions
    assert prepare_source.SOURCE_URL.endswith(f"/v{prepare_source.CVAT_VERSION}")


def test_cvat_base_images_pin_a_digest() -> None:
    """A rebuild must use the same base image, even if CVAT pushes the tag again."""
    for path, image in (
        ("vision/cvat/k8s/Dockerfile.cvat-server", "cvat/server"),
        ("vision/cvat/k8s/Dockerfile.cvat-semantic-frontend", "cvat/ui"),
    ):
        lines = [
            line
            for line in (REPO_ROOT / path).read_text().splitlines()
            if line.startswith(f"FROM {image}:")
        ]
        assert len(lines) == 1, (path, lines)
        assert_pinned(lines[0].removeprefix("FROM "), image, r"v[0-9.]+")


def test_the_text_prompt_patch_targets_the_submit_method() -> None:
    """From CVAT 2.81.0 the request body is built in ``submitInteraction``."""
    patch = (REPO_ROOT / "vision" / "cvat" / "ui" / "sam3-text-prompt.patch").read_text()

    assert "text_prompts?: string[];" in patch
    assert "activeInteractor!.id === 'pth-facebookresearch-sam3'" in patch
    assert "text_prompts: [labels.find((label) => label.id === activeLabelID)!.name]," in patch
    assert "useLabelTextPrompt: false," in patch
    assert "<Text>Label name as a text prompt</Text>" in patch
