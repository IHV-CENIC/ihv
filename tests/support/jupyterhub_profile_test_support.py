"""Shared YAML loading and the custom profile images for JupyterHub profile tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned

REPO_ROOT = Path(__file__).resolve().parents[2]

# The profiles that run an image of ours. Each image is ``<name in lower case>-jupyterhub``.
CUSTOM_PROFILES = ("YOLO", "SAM3", "Nerfstudio")


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load one repository YAML file."""
    return yaml.safe_load(path.read_text())


def _profile(display_name: str) -> dict[str, Any]:
    """Return one JupyterHub profile from the Helm values file."""
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
    profiles = config["singleuser"]["profileList"]
    return next(profile for profile in profiles if profile["display_name"] == display_name)


def custom_profile_image(display_name: str) -> str:
    """Return the image of one custom profile, after a check that it is our pinned build."""
    image = _profile(display_name)["kubespawner_override"]["image_spec"]
    assert_pinned(image, f"{OUR_REGISTRY}{display_name.lower()}-jupyterhub")
    return image


__all__ = ["CUSTOM_PROFILES", "REPO_ROOT", "_load_yaml", "_profile", "custom_profile_image"]
