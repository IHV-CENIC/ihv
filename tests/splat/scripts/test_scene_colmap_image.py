"""Scene profiles that map on the GPU must pin a COLMAP runner with the GPU solver."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIGS = ROOT / "splat/configs"
CASPAR_RUNNER = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner-caspar@sha256:"
# The default profile and the real scene profiles. The example profiles keep placeholders.
PROFILES = [
    "scene.yaml",
    "scenes/h4-20260107.yaml",
    "scenes/h4-20260107-multisource.yaml",
    "scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml",
    "scenes/p-2026-07-24-mini-cross-grid.yaml",
]


def _env(path: Path) -> dict[str, str]:
    return {key: str(value) for key, value in yaml.safe_load(path.read_text())["env"].items()}


@pytest.mark.parametrize("profile", PROFILES)
def test_gpu_mapping_profiles_pin_the_caspar_runner(profile):
    """``scene_env.sh`` loads the profile first, and ``scene_defaults.yaml`` fills the rest.

    Run v2 failed at mapping on the plain runner, which has no GPU solver. Run v7 passed on
    ``colmap-runner-caspar@sha256:d50f357b…``.
    """
    env = _env(CONFIGS / "scene_defaults.yaml") | _env(CONFIGS / profile)

    assert env["COLMAP_MAPPER_USE_GPU"] == "1"
    assert env["COLMAP_IMAGE"].startswith(CASPAR_RUNNER)
