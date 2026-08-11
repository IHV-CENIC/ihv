"""Validate ThingsBoard upgrade-backup requests and select live resources.

The backup command supplies operator input and read-only Kubernetes responses. This module
owns the pure safety policy that validates requests before cluster access and selects each
live resource before the command uses it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_DEPLOYMENT = "thingsboard-dind-auto"
DEFAULT_MANAGER_CONTAINER = "thingsboard-manager"
DEFAULT_BACKUP_ROOT = "/backup/docker/thingsboard-upgrade"
DEFAULT_TARGET_VERSION = "4.3.1.3"
_VERSION_PATTERN = re.compile(r"^[0-9]+(?:\.[0-9]+){2,3}$")
_BACKUP_ROOT_PATTERN = re.compile(r"^/backup/docker/thingsboard-upgrade(?:/[A-Za-z0-9._-]+)*$")


@dataclass(frozen=True)
class UpgradeBackupRequest:
    """Hold operator-selected live deployment and backup settings.

    Attributes:
        namespace: Kubernetes namespace containing the active deployment.
        deployment: Name of the active nested-Compose deployment.
        manager_container: Pod container used to run remote backup helpers.
        backup_root: Dedicated backup-PVC directory for verified bundles.
        target_version: Numeric ThingsBoard release rehearsed by the clone drill.
        upgrade_drill: Whether to migrate the restored clone after backup verification.
        existing_backup: Optional verified bundle reused for a drill retry.
    """

    namespace: str = DEFAULT_NAMESPACE
    deployment: str = DEFAULT_DEPLOYMENT
    manager_container: str = DEFAULT_MANAGER_CONTAINER
    backup_root: str = DEFAULT_BACKUP_ROOT
    target_version: str = DEFAULT_TARGET_VERSION
    upgrade_drill: bool = False
    existing_backup: str | None = None


def validate_upgrade_backup_request(request: UpgradeBackupRequest) -> UpgradeBackupRequest:
    """Normalize and validate one operator request before cluster access.

    Args:
        request: Raw command settings parsed from operator arguments.

    Returns:
        A request with normalized backup paths and a validated target version.

    Raises:
        ValueError: If a path escapes the backup mount, the target tag is unsafe, or an
            existing bundle is requested without a clone drill.
    """

    target_version = _validated_target_version(request.target_version)
    backup_root = _validated_backup_root(request.backup_root)
    existing_backup = request.existing_backup
    if existing_backup:
        existing_backup = _validated_backup_root(existing_backup)
        if not existing_backup.startswith(f"{backup_root}/"):
            raise ValueError("Existing backup must be below the configured backup root")
        if not request.upgrade_drill:
            raise ValueError("--existing-backup requires --upgrade-drill")
    return replace(
        request,
        backup_root=backup_root,
        existing_backup=existing_backup,
        target_version=target_version,
    )


def select_ready_upgrade_pod(pod_list: dict[str, Any]) -> str:
    """Return the sole running Pod whose reported containers are all ready.

    Args:
        pod_list: Kubernetes Pod list response for the active deployment selector.

    Returns:
        Name of the only fully ready running Pod.

    Raises:
        ValueError: If the response contains zero or multiple qualifying Pods.
    """

    ready_names: list[str] = []
    for item in pod_list.get("items", []):
        if item.get("status", {}).get("phase") != "Running":
            continue
        statuses = item.get("status", {}).get("containerStatuses") or []
        if statuses and all(status.get("ready") is True for status in statuses):
            name = item.get("metadata", {}).get("name")
            if isinstance(name, str) and name:
                ready_names.append(name)
    if len(ready_names) != 1:
        raise ValueError(
            "Expected exactly one running, fully ready ThingsBoard Pod; "
            f"found {ready_names or 'none'}"
        )
    return ready_names[0]


def upgrade_backup_snapshot_resources(deployment: dict[str, Any]) -> list[str]:
    """Return stable live-object names needed to reconstruct the deployment.

    Args:
        deployment: Active ThingsBoard Deployment response.

    Returns:
        Deduplicated deployment, configuration, network, and PVC resource names.

    Raises:
        KeyError: If the deployment payload has no metadata name.
    """

    resources = [
        f"deployment/{deployment['metadata']['name']}",
        "configmap/thingsboard-dind-compose",
        "service/thingsboard-dind",
        "service/thingsboard-dind-lb",
        "ingress/thingsboard-ingress",
        "ingress/tb-ingress",
        "ingress/thingsboard-mqtt-ingress",
    ]
    for volume in (
        deployment.get("spec", {}).get("template", {}).get("spec", {}).get("volumes", [])
    ):
        claim_name = (volume.get("persistentVolumeClaim") or {}).get("claimName")
        if isinstance(claim_name, str) and claim_name:
            resources.append(f"pvc/{claim_name}")
    return list(dict.fromkeys(resources))


def _validated_target_version(version: str) -> str:
    """Reject unpinned or shell-like ThingsBoard image tags.

    Args:
        version: Candidate numeric release tag.

    Returns:
        The unchanged validated tag.

    Raises:
        ValueError: If the tag is not a three- or four-component numeric release.
    """

    if not _VERSION_PATTERN.fullmatch(version):
        raise ValueError(f"Invalid ThingsBoard target version: {version!r}")
    return version


def _validated_backup_root(path: str) -> str:
    """Normalize a path confined to the dedicated backup PVC mount.

    Args:
        path: Candidate remote bundle root or child path.

    Returns:
        The validated path without trailing slashes.

    Raises:
        ValueError: If the path escapes the dedicated mount or contains unsafe segments.
    """

    normalized = path.rstrip("/")
    parts = Path(normalized).parts
    if not _BACKUP_ROOT_PATTERN.fullmatch(normalized) or any(
        part in {".", ".."} for part in parts
    ):
        raise ValueError(f"Invalid ThingsBoard backup root: {path!r}")
    return normalized


__all__ = [
    "DEFAULT_BACKUP_ROOT",
    "DEFAULT_DEPLOYMENT",
    "DEFAULT_MANAGER_CONTAINER",
    "DEFAULT_NAMESPACE",
    "DEFAULT_TARGET_VERSION",
    "UpgradeBackupRequest",
    "select_ready_upgrade_pod",
    "upgrade_backup_snapshot_resources",
    "validate_upgrade_backup_request",
]
