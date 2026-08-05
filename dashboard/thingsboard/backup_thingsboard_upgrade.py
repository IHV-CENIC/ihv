#!/usr/bin/env python3
"""Create and validate a no-downtime ThingsBoard pre-upgrade backup bundle."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Sequence


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_DEPLOYMENT = "thingsboard-dind-auto"
DEFAULT_MANAGER_CONTAINER = "thingsboard-manager"
DEFAULT_BACKUP_ROOT = "/backup/docker/thingsboard-upgrade"
DEFAULT_TARGET_VERSION = "4.3.1.3"
_VERSION_PATTERN = re.compile(r"^[0-9]+(?:\.[0-9]+){2,3}$")
_BACKUP_ROOT_PATTERN = re.compile(r"^/backup/docker/thingsboard-upgrade(?:/[A-Za-z0-9._-]+)*$")
_HELPER_DIR = Path(__file__).resolve().parent
_BACKUP_HELPER = _HELPER_DIR / "thingsboard_upgrade_backup_remote.sh"
_DRILL_HELPER = _HELPER_DIR / "thingsboard_upgrade_drill_remote.sh"


@dataclass(frozen=True)
class UpgradeBackupRequest:
    """Operator-selected live deployment and backup settings."""

    namespace: str = DEFAULT_NAMESPACE
    deployment: str = DEFAULT_DEPLOYMENT
    manager_container: str = DEFAULT_MANAGER_CONTAINER
    backup_root: str = DEFAULT_BACKUP_ROOT
    target_version: str = DEFAULT_TARGET_VERSION
    upgrade_drill: bool = False
    existing_backup: str | None = None


def select_ready_pod(pod_list: dict[str, Any]) -> str:
    """Return the sole running, ready Pod name from a Kubernetes list response."""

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


def validate_target_version(version: str) -> str:
    """Validate a numeric ThingsBoard image tag before passing it to Docker."""

    if not _VERSION_PATTERN.fullmatch(version):
        raise ValueError(f"Invalid ThingsBoard target version: {version!r}")
    return version


def validate_backup_root(path: str) -> str:
    """Restrict remote writes to the dedicated backup PVC mount."""

    normalized = path.rstrip("/")
    parts = Path(normalized).parts
    if not _BACKUP_ROOT_PATTERN.fullmatch(normalized) or any(
        part in {".", ".."} for part in parts
    ):
        raise ValueError(f"Invalid ThingsBoard backup root: {path!r}")
    return normalized


def snapshot_resource_names(deployment: dict[str, Any]) -> list[str]:
    """Return the live objects needed to reconstruct the active deployment."""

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


def _run(
    args: Sequence[str],
    *,
    input_bytes: bytes | None = None,
) -> bytes:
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


def _kubectl_json(namespace: str, *args: str) -> dict[str, Any]:
    payload = _run(("kubectl", "-n", namespace, *args, "-o", "json"))
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("kubectl did not return an object-shaped JSON response")
    return value


def _exec_script(
    request: UpgradeBackupRequest,
    pod_name: str,
    helper: Path,
    *remote_args: str,
) -> str:
    script = helper.read_bytes()
    output = _run(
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
        input_bytes=script,
    )
    return output.decode("utf-8", errors="replace")


def create_upgrade_backup(request: UpgradeBackupRequest) -> tuple[str, str]:
    """Create the live bundle and optionally migrate a restored clone."""

    target_version = validate_target_version(request.target_version)
    backup_root = validate_backup_root(request.backup_root)
    deployment = _kubectl_json(
        request.namespace,
        "get",
        f"deployment/{request.deployment}",
    )
    selector = f"app={request.deployment}"
    pods = _kubectl_json(request.namespace, "get", "pods", "-l", selector)
    pod_name = select_ready_pod(pods)
    if request.existing_backup:
        backup_dir = validate_backup_root(request.existing_backup)
        if not backup_dir.startswith(f"{backup_root}/"):
            raise ValueError("Existing backup must be below the configured backup root")
        if not request.upgrade_drill:
            raise ValueError("--existing-backup requires --upgrade-drill")
        summary = ""
    else:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = f"{backup_root}/{stamp}"
        summary = _exec_script(request, pod_name, _BACKUP_HELPER, backup_dir)

        resources = snapshot_resource_names(deployment)
        kubernetes_yaml = _run(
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
        _run(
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
        _exec_script(request, pod_name, _BACKUP_HELPER, "--finalize", backup_dir)

    if request.upgrade_drill:
        summary += _exec_script(
            request,
            pod_name,
            _DRILL_HELPER,
            backup_dir,
            target_version,
        )
        _exec_script(request, pod_name, _BACKUP_HELPER, "--finalize", backup_dir)

    return backup_dir, summary


def _parse_args(argv: Sequence[str] | None = None) -> UpgradeBackupRequest:
    parser = argparse.ArgumentParser(
        description=(
            "Create a transaction-consistent logical ThingsBoard backup without stopping "
            "the live service."
        )
    )
    parser.add_argument("--namespace", default=DEFAULT_NAMESPACE)
    parser.add_argument("--deployment", default=DEFAULT_DEPLOYMENT)
    parser.add_argument("--manager-container", default=DEFAULT_MANAGER_CONTAINER)
    parser.add_argument("--backup-root", default=DEFAULT_BACKUP_ROOT)
    parser.add_argument("--target-version", default=DEFAULT_TARGET_VERSION)
    parser.add_argument(
        "--upgrade-drill",
        action="store_true",
        help="restore the dump and run the target's database migration against the clone",
    )
    parser.add_argument(
        "--existing-backup",
        help="retry the upgrade drill against an existing verified bundle",
    )
    args = parser.parse_args(argv)
    return UpgradeBackupRequest(
        namespace=args.namespace,
        deployment=args.deployment,
        manager_container=args.manager_container,
        backup_root=args.backup_root,
        target_version=args.target_version,
        upgrade_drill=args.upgrade_drill,
        existing_backup=args.existing_backup,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the guarded backup command and print its remote evidence path."""

    try:
        backup_dir, summary = create_upgrade_backup(_parse_args(argv))
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ThingsBoard upgrade backup failed: {exc}", file=sys.stderr)
        return 1
    print(summary, end="" if summary.endswith("\n") else "\n")
    print(f"Verified backup bundle: {backup_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
