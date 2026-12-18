"""Execute Kubernetes transport for guarded ThingsBoard upgrade backups.

This module owns object-shaped JSON decoding, streamed remote helpers, and
reconstruction-resource snapshots. ``common.io.kubectl`` runs each kubectl command. Request
validation, resource selection, and backup sequencing remain with their direct policy and
command owners.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from common.io import kubectl
from sensors.thingsboard.upgrade_backup.policy import UpgradeBackupRequest


def kubectl_json(namespace: str, *args: str) -> dict[str, Any]:
    """Run a namespace-scoped kubectl query and decode an object response.

    Args:
        namespace: Kubernetes namespace passed to kubectl.
        *args: Resource query arguments inserted before ``-o json``.

    Returns:
        Decoded object-shaped Kubernetes response.

    Raises:
        json.JSONDecodeError: If kubectl emits invalid JSON.
        ValueError: If the decoded response is not an object.
        OSError: If kubectl cannot be launched.
        kubectl.KubectlError: If kubectl exits unsuccessfully.
    """

    value = kubectl.run_json(*args, "-o", "json", namespace=namespace)
    if not isinstance(value, dict):
        raise ValueError("kubectl did not return an object-shaped JSON response")
    return value


def _exec_in_manager(
    request: UpgradeBackupRequest, pod_name: str, command: Sequence[str], input_text: str
) -> str:
    """Run one command in the manager container with text on standard input."""

    return kubectl.run(
        "exec",
        "-i",
        pod_name,
        "-c",
        request.manager_container,
        "--",
        *command,
        namespace=request.namespace,
        input_text=input_text,
    )


def run_remote_helper(
    request: UpgradeBackupRequest,
    pod_name: str,
    helper: Path,
    *remote_args: str,
) -> str:
    """Stream one checked-in helper into the selected manager container.

    Args:
        request: Validated namespace and manager-container settings.
        pod_name: Ready live Pod selected by the direct policy owner.
        helper: Checked-in UTF-8 shell helper to stream through kubectl exec.
        *remote_args: Arguments presented to the helper after ``sh -s --``.

    Returns:
        Remote-helper standard output.

    Raises:
        OSError: If the helper cannot be read or kubectl cannot be launched.
        UnicodeDecodeError: If the helper is not UTF-8 text.
        kubectl.KubectlError: If kubectl or the remote helper exits unsuccessfully.
    """

    return _exec_in_manager(
        request,
        pod_name,
        ("sh", "-s", "--", *remote_args),
        helper.read_text(encoding="utf-8"),
    )


def snapshot_kubernetes_resources(
    request: UpgradeBackupRequest,
    pod_name: str,
    resources: Sequence[str],
    backup_dir: str,
) -> None:
    """Write the selected Kubernetes reconstruction resources into a remote bundle.

    Args:
        request: Validated namespace and manager-container settings.
        pod_name: Ready live Pod receiving the reconstruction snapshot.
        resources: Exact Kubernetes resource names selected by the policy owner.
        backup_dir: Validated remote backup directory.

    Raises:
        OSError: If kubectl cannot be launched.
        kubectl.KubectlError: If either kubectl command exits unsuccessfully.
    """

    kubernetes_yaml = kubectl.run("get", *resources, "-o", "yaml", namespace=request.namespace)
    _exec_in_manager(
        request,
        pod_name,
        ("sh", "-c", 'umask 077; cat > "$1/kubernetes.yaml"', "--", backup_dir),
        kubernetes_yaml,
    )


__all__ = ["kubectl_json", "run_remote_helper", "snapshot_kubernetes_resources"]
