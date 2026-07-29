"""Kubernetes resource profiles for selected full-media extractor runs.

The generic Dagster run launcher deliberately stays small because it also runs
lightweight report and orchestration jobs. A selected full-media extractor is
different: it is an explicitly requested, short-lived batch workload. This
module gives that job a run-tag override so Kubernetes schedules the selected
profile only for the duration of that Job.
"""

from __future__ import annotations

import json as _json
import os as _os
from typing import Any


SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV = "MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE"
DEFAULT_SORTED_EXTRACTOR_RESOURCE_PROFILE = "throughput"

_RESOURCE_PROFILES: dict[str, dict[str, Any]] = {
    "small": {
        "extractor_workers": 4,
        "resources": {
            "requests": {"cpu": "4", "memory": "8Gi"},
            "limits": {"cpu": "4", "memory": "16Gi"},
        },
    },
    "throughput": {
        "extractor_workers": 16,
        "resources": {
            "requests": {"cpu": "16", "memory": "32Gi"},
            "limits": {"cpu": "16", "memory": "64Gi"},
        },
    },
    "large": {
        "extractor_workers": 32,
        "resources": {
            "requests": {"cpu": "32", "memory": "64Gi"},
            "limits": {"cpu": "32", "memory": "128Gi"},
        },
    },
}


def sorted_extractor_resource_profile_name() -> str:
    """Return the configured resource profile name for selected extractor Jobs.

    Raises:
        ValueError: If the configured profile is not one of the supported names.
    """

    profile_name = (
        _os.environ.get(
            SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV,
            DEFAULT_SORTED_EXTRACTOR_RESOURCE_PROFILE,
        )
        .strip()
        .lower()
    )
    if profile_name not in _RESOURCE_PROFILES:
        supported = ", ".join(sorted(_RESOURCE_PROFILES))
        raise ValueError(
            f"{SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV} must be one of {supported}; "
            f"got {profile_name!r}"
        )
    return profile_name


def sorted_extractor_resource_profile() -> dict[str, Any]:
    """Return a copy of the selected full-media extractor resource profile."""

    profile = _RESOURCE_PROFILES[sorted_extractor_resource_profile_name()]
    resources = profile["resources"]
    return {
        "extractor_workers": int(profile["extractor_workers"]),
        "resources": {
            "requests": dict(resources["requests"]),
            "limits": dict(resources["limits"]),
        },
    }


def sorted_extractor_k8s_tags() -> dict[str, str]:
    """Return the Dagster run tag that overrides generic launcher resources.

    Dagster merges ``dagster-k8s/config`` into ``K8sRunLauncher`` configuration
    when it creates the run Job. This keeps the larger request scoped to this
    explicit batch job; completed pods release their allocation immediately.
    """

    profile = sorted_extractor_resource_profile()
    k8s_config = {"container_config": {"resources": profile["resources"]}}
    return {"dagster-k8s/config": _json.dumps(k8s_config, sort_keys=True)}


__all__ = [
    "DEFAULT_SORTED_EXTRACTOR_RESOURCE_PROFILE",
    "SORTED_EXTRACTOR_RESOURCE_PROFILE_ENV",
    "sorted_extractor_k8s_tags",
    "sorted_extractor_resource_profile",
    "sorted_extractor_resource_profile_name",
]
