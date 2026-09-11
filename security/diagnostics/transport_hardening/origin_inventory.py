"""Report Kubernetes fields that contain legacy ThingsBoard HTTP origins."""

import json
import subprocess
from collections.abc import Iterator
from typing import Any


_ORIGINS = ("http://67.58.49.53", "http://thingsboard.nrp-nautilus.io")


def report_origin_inventory(namespace: str) -> None:
    """Query one namespace and print matching resource names and field paths.

    Args:
        namespace: Kubernetes namespace to inspect.

    Raises:
        subprocess.CalledProcessError: If kubectl fails.
        ValueError: If kubectl returns invalid JSON.
        KeyError: If required resource fields are absent.
    """

    resources = json.loads(
        subprocess.check_output(
            [
                "kubectl",
                "get",
                "deployments,statefulsets,cronjobs,configmaps",
                "-n",
                namespace,
                "-o",
                "json",
            ]
        )
    )
    for resource in resources["items"]:
        for path in _origin_paths(resource.get("spec", resource.get("data", {}))):
            print(
                resource["kind"],
                resource["metadata"]["name"],
                path,
                "contains legacy ThingsBoard HTTP origin",
            )


def _origin_paths(value: Any, path: str = "") -> Iterator[str]:
    """Yield matching JSON field paths in dictionary and list order."""

    if isinstance(value, dict):
        for key, child in value.items():
            yield from _origin_paths(child, path + "/" + key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _origin_paths(child, path + "/" + str(index))
    elif isinstance(value, str) and any(origin in value for origin in _ORIGINS):
        yield path
