"""Resolve the mounted Dagster instance before an operational release."""

from collections.abc import Callable
from typing import Any


GetObject = Callable[[str, str], dict[str, Any]]
DEPLOYMENTS = ("map-dagster-daemon", "map-dagster-webserver")


def _mounted_instance_name(deployment: dict[str, Any]) -> str:
    name = deployment.get("metadata", {}).get("name", "deployment")
    pod = deployment.get("spec", {}).get("template", {}).get("spec", {})
    mounts = [
        mount
        for container in pod.get("containers", [])
        for mount in container.get("volumeMounts", [])
        if mount.get("mountPath") == "/dagster-home/dagster.yaml"
    ]
    if len(mounts) != 1 or mounts[0].get("subPath") != "dagster.yaml":
        raise ValueError(f"{name}: require one mounted dagster.yaml file")
    volumes = [
        volume
        for volume in pod.get("volumes", [])
        if volume.get("name") == mounts[0].get("name")
    ]
    if len(volumes) != 1:
        raise ValueError(f"{name}: require one instance volume")
    source = volumes[0].get("configMap", {})
    if not isinstance(source, dict):
        raise ValueError(f"{name}: require a direct instance ConfigMap reference")
    items = source.get("items")
    if items is not None:
        selected = [item for item in items if item.get("path") == "dagster.yaml"]
        if len(selected) != 1 or selected[0].get("key") != "dagster.yaml":
            raise ValueError(f"{name}: require the mounted dagster.yaml key")
    configmap = source.get("name")
    if not isinstance(configmap, str) or not configmap:
        raise ValueError(f"{name}: require a direct instance ConfigMap reference")
    return configmap


def load_instance_configmap(get: GetObject, expected_name: str) -> dict[str, Any]:
    """Read both active consumers and require the operator's exact expected name."""

    if not expected_name or expected_name != expected_name.strip():
        raise ValueError("Require a nonempty expected ConfigMap name without outer spaces")
    for deployment_name in DEPLOYMENTS:
        deployment = get("deployment", deployment_name)
        if deployment.get("metadata", {}).get("name") != deployment_name:
            raise ValueError(f"Require the selected Deployment {deployment_name}")
        actual_name = _mounted_instance_name(deployment)
        if actual_name != expected_name:
            raise ValueError(
                f"{deployment_name}: mounted ConfigMap {actual_name} does not match "
                f"expected {expected_name}"
            )
    configmap = get("configmap", actual_name)
    metadata = configmap.get("metadata", {})
    if metadata.get("name") != actual_name:
        raise ValueError("Require the selected instance ConfigMap")
    if not metadata.get("uid") or not metadata.get("resourceVersion"):
        raise ValueError("Require instance ConfigMap UID and resource version")
    if not isinstance(configmap.get("data", {}).get("dagster.yaml"), str):
        raise ValueError("Require dagster.yaml in the instance ConfigMap")
    return configmap


def instance_patch(configmap: dict[str, Any], replacement: str) -> list[dict[str, Any]]:
    """Keep the selected object identity and data intact until the guarded patch."""

    return [
        {"op": "test", "path": "/metadata/uid", "value": configmap["metadata"]["uid"]},
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": configmap["metadata"]["resourceVersion"],
        },
        {
            "op": "test",
            "path": "/data/dagster.yaml",
            "value": configmap["data"]["dagster.yaml"],
        },
        {"op": "replace", "path": "/data/dagster.yaml", "value": replacement},
    ]
