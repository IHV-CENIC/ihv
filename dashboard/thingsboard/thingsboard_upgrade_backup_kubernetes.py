"""Execute Kubernetes transport for guarded ThingsBoard upgrade backups.

This module owns checked kubectl subprocesses, object-shaped JSON decoding, streamed remote
helpers, and reconstruction-resource snapshots. Request validation, resource selection, and
backup sequencing remain with their direct policy and command owners.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any, Sequence

from dashboard.thingsboard.thingsboard_upgrade_backup_policy import UpgradeBackupRequest


def _run_checked(
    args: Sequence[str],
    *,
    input_bytes: bytes | None = None,
) -> bytes:
    """Run one checked subprocess and return its standard output."""

    completed = subprocess.run(
        list(args),
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode:
        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Command failed ({completed.returncode}): {stderr}")
    return completed.stdout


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
        RuntimeError: If kubectl exits unsuccessfully.
    """

    value = json.loads(_run_checked(("kubectl", "-n", namespace, *args, "-o", "json")))
    if not isinstance(value, dict):
        raise ValueError("kubectl did not return an object-shaped JSON response")
    return value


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
        helper: Checked-in shell helper to stream through kubectl exec.
        *remote_args: Arguments presented to the helper after ``sh -s --``.

    Returns:
        Decoded remote-helper standard output.

    Raises:
        OSError: If the helper cannot be read or kubectl cannot be launched.
        RuntimeError: If kubectl or the remote helper exits unsuccessfully.
    """

    output = _run_checked(
        (
            "kubectl",
            "-n",
            request.namespace,
            "exec",
            "-i",
            pod_name,
            "-c",
            request.manager_container,
            "--",
            "sh",
            "-s",
            "--",
            *remote_args,
        ),
        input_bytes=helper.read_bytes(),
    )
    return output.decode("utf-8", errors="replace")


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
        RuntimeError: If either kubectl command exits unsuccessfully.
    """

    kubernetes_yaml = _run_checked(
        (
            "kubectl",
            "-n",
            request.namespace,
            "get",
            *resources,
            "-o",
            "yaml",
        )
    )
    _run_checked(
        (
            "kubectl",
            "-n",
            request.namespace,
            "exec",
            "-i",
            pod_name,
            "-c",
            request.manager_container,
            "--",
            "sh",
            "-c",
            'umask 077; cat > "$1/kubernetes.yaml"',
            "--",
            backup_dir,
        ),
        input_bytes=kubernetes_yaml,
    )


__all__ = ["kubectl_json", "run_remote_helper", "snapshot_kubernetes_resources"]
