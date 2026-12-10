#!/usr/bin/env python3
"""Give the GitLab runner an image-backed startup and a settings-only ConfigMap."""

from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import re
import sys
from typing import Any

import yaml


NAME = "ihv-image-runner-gitlab-runner"
CHART = "gitlab-runner-0.94.4"
UPSTREAM_IMAGE = (
    "registry.gitlab.com/gitlab-org/gitlab-runner:alpine-v19.5.4@"
    "sha256:3fee5b2d222661e4d05041beda3fabb7c48fa035ba389f9d09e59fb398e2b4f5"
)
IMAGE_REPOSITORY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-gitlab-runner"
SCRIPT_DIR = Path(__file__).with_name("scripts")
SCRIPT_KEYS = ("check-live", "entrypoint", "pre-entrypoint-script", "register-the-runner")
CONFIG_KEYS = ("config.toml", "config.template.toml")


def _resource(documents: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    matches = [
        doc
        for doc in documents
        if doc["kind"] == kind
        and doc["metadata"]["name"] == NAME
        and doc["metadata"]["namespace"] == "ihv-cenic"
    ]
    if len(matches) != 1 or matches[0]["metadata"]["labels"].get("chart") != CHART:
        raise ValueError(f"Expected the {CHART} {kind} named {NAME} in ihv-cenic.")
    return matches[0]


def render(documents: list[dict[str, Any]], image: str) -> list[dict[str, Any]]:
    """Pin the manager image, mount the chart's TOML, and drop the chart's script ConfigMap."""
    if not re.fullmatch(re.escape(IMAGE_REPOSITORY) + r"@sha256:[0-9a-f]{64}", image):
        raise ValueError("Use the GitLab runner image digest from its CI receipt.")
    legacy = _resource(documents, "ConfigMap")
    config = legacy["data"]
    if config.keys() != set(SCRIPT_KEYS + CONFIG_KEYS):
        raise ValueError("Unexpected keys in the runner ConfigMap.")
    for key in SCRIPT_KEYS:
        if config[key] != (SCRIPT_DIR / key).read_text():
            raise ValueError(f"The rendered runner script differs from the image: {key}.")

    original = _resource(documents, "Deployment")
    deployment = deepcopy(original)
    template = deployment["spec"]["template"]
    if not template["metadata"]["annotations"].get("checksum/configmap"):
        raise ValueError("The Deployment needs a checksum to refresh the TOML mounts.")
    pod = template["spec"]
    manager = next(container for container in pod["containers"] if container["name"] == NAME)
    if manager["image"] != UPSTREAM_IMAGE:
        raise ValueError("The rendered runner image differs from the packaged base.")
    mount = {"name": "configmaps", "mountPath": "/configmaps"}
    volume = {"name": "configmaps", "configMap": {"name": NAME}}
    if manager["volumeMounts"].count(mount) != 1 or pod["volumes"].count(volume) != 1:
        raise ValueError("Expected one chart ConfigMap volume and directory mount.")

    settings = deepcopy(legacy)
    settings_name = NAME + "-settings"
    if any(
        doc["kind"] == "ConfigMap" and doc["metadata"]["name"] == settings_name
        for doc in documents
    ):
        raise ValueError("The rendered chart already contains the runner settings ConfigMap.")
    settings["metadata"]["name"] = settings_name
    settings["data"] = {key: config[key] for key in CONFIG_KEYS}
    volume_index = pod["volumes"].index(volume)
    pod["volumes"][volume_index]["configMap"]["name"] = settings_name

    mounts = manager["volumeMounts"]
    mount_index = mounts.index(mount)
    mounts[mount_index : mount_index + 1] = [
        {
            "name": "configmaps",
            "mountPath": f"/configmaps/{key}",
            "subPath": key,
            "readOnly": True,
        }
        for key in CONFIG_KEYS
    ]
    manager["image"] = image
    return [
        deployment if doc is original else doc for doc in documents if doc is not legacy
    ] + [settings]


def main() -> None:
    """Validate Helm's stream before emitting a complete replacement stream."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    args = parser.parse_args()
    try:
        documents = [doc for doc in yaml.safe_load_all(sys.stdin) if doc is not None]
        resources = render(documents, args.image)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    except (KeyError, StopIteration, TypeError, yaml.YAMLError):
        parser.exit(1, "Unexpected resource structure in the Helm output.\n")
    yaml.safe_dump_all(resources, sys.stdout, sort_keys=False)


if __name__ == "__main__":
    main()
