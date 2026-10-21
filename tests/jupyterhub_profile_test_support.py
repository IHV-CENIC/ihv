"""Shared YAML loading and pinned image fixtures for JupyterHub profile tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


CUSTOM_PROFILE_IMAGES = {
    "YOLO": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/yolo-jupyterhub@"
        "sha256:1aa168efa41b8eb8ab268c453ed90fe3652c59df32babfb4ab30f8e449f93ea0"
    ),
    "SAM3": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/sam3-jupyterhub@"
        "sha256:20fcd296ed74150d42de26a5dab9319bd9257394cbca6354b9e45a17176f30b7"
    ),
    "Nerfstudio": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub@"
        "sha256:1a6b912c7335e170bae2f04d9f79ec52c4cea1a9f95242147a6c15ea19426cf7"
    ),
}


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load one repository YAML file."""
    return yaml.safe_load(path.read_text())


def _profile(display_name: str) -> dict[str, Any]:
    """Return one JupyterHub profile from the Helm values file."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    profiles = config["singleuser"]["profileList"]
    return next(profile for profile in profiles if profile["display_name"] == display_name)


__all__ = ["CUSTOM_PROFILE_IMAGES", "REPO_ROOT", "_load_yaml", "_profile"]
