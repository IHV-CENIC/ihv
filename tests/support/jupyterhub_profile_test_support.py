"""Shared YAML loading and pinned image fixtures for JupyterHub profile tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]


CUSTOM_PROFILE_IMAGES = {
    "YOLO": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/yolo-jupyterhub@"
        "sha256:cf285e360e3eea63e3a43bf92e1a4acfdedf52c2c78e69d4d8b2b2f6b355e6b4"
    ),
    "SAM3": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/sam3-jupyterhub@"
        "sha256:28c38cc185b4436a6a427be5f861ef225ce923de87c18e6b6c42325b7db8e1c7"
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
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
    profiles = config["singleuser"]["profileList"]
    return next(profile for profile in profiles if profile["display_name"] == display_name)


__all__ = ["CUSTOM_PROFILE_IMAGES", "REPO_ROOT", "_load_yaml", "_profile"]
