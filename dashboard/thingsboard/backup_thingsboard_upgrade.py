#!/usr/bin/env python3
"""Execute the guarded ThingsBoard pre-upgrade backup and clone drill.

Pure request validation and live-resource selection belong to
:mod:`dashboard.thingsboard.thingsboard_upgrade_backup_policy`; this command owns kubectl,
remote-helper, output, and CLI orchestration.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Sequence

from dashboard.thingsboard import thingsboard_upgrade_backup_policy as _backup_policy

_HELPER_DIR = Path(__file__).resolve().parent
_BACKUP_HELPER = _HELPER_DIR / "thingsboard_upgrade_backup_remote.sh"
_DRILL_HELPER = _HELPER_DIR / "thingsboard_upgrade_drill_remote.sh"


def _run(
    args: Sequence[str],
    *,
    input_bytes: bytes | None = None,
) -> bytes:
    """Run one checked subprocess and return its standard output.

    Args:
        args: Exact executable and arguments to run without a shell.
        input_bytes: Optional bytes streamed to the subprocess standard input.

    Returns:
        Captured standard-output bytes.

    Raises:
        OSError: If the executable cannot be launched.
        RuntimeError: If the command exits unsuccessfully.
    """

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

    payload = _run(("kubectl", "-n", namespace, *args, "-o", "json"))
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("kubectl did not return an object-shaped JSON response")
    return value


def _exec_script(
    request: _backup_policy.UpgradeBackupRequest,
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


def _create_upgrade_backup(
    request: _backup_policy.UpgradeBackupRequest,
) -> tuple[str, str]:
    """Create the live bundle and optionally migrate a restored clone.

    Args:
        request: Raw operator settings to validate before cluster access.

    Returns:
        The verified remote bundle path and combined helper summary output.

    Raises:
        OSError: If a helper cannot be read or an executable cannot be launched.
        RuntimeError: If a local or remote command exits unsuccessfully.
        ValueError: If request or live Kubernetes safety policy fails.
        json.JSONDecodeError: If kubectl emits invalid JSON.
    """

    request = _backup_policy.validate_upgrade_backup_request(request)
    deployment = _kubectl_json(
        request.namespace,
        "get",
        f"deployment/{request.deployment}",
    )
    selector = f"app={request.deployment}"
    pods = _kubectl_json(request.namespace, "get", "pods", "-l", selector)
    pod_name = _backup_policy.select_ready_upgrade_pod(pods)
    if request.existing_backup:
        backup_dir = request.existing_backup
        summary = ""
    else:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = f"{request.backup_root}/{stamp}"
        summary = _exec_script(request, pod_name, _BACKUP_HELPER, backup_dir)

        resources = _backup_policy.upgrade_backup_snapshot_resources(deployment)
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
            request.target_version,
        )
        _exec_script(request, pod_name, _BACKUP_HELPER, "--finalize", backup_dir)

    return backup_dir, summary


def _parse_args(
    argv: Sequence[str] | None = None,
) -> _backup_policy.UpgradeBackupRequest:
    """Parse command arguments into an unvalidated backup request.

    Args:
        argv: Optional argument sequence; defaults to the process arguments.

    Returns:
        Operator settings ready for direct-policy validation.
    """

    parser = argparse.ArgumentParser(
        description=(
            "Create a transaction-consistent logical ThingsBoard backup without stopping "
            "the live service."
        )
    )
    parser.add_argument("--namespace", default=_backup_policy.DEFAULT_NAMESPACE)
    parser.add_argument("--deployment", default=_backup_policy.DEFAULT_DEPLOYMENT)
    parser.add_argument(
        "--manager-container", default=_backup_policy.DEFAULT_MANAGER_CONTAINER
    )
    parser.add_argument("--backup-root", default=_backup_policy.DEFAULT_BACKUP_ROOT)
    parser.add_argument("--target-version", default=_backup_policy.DEFAULT_TARGET_VERSION)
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
    return _backup_policy.UpgradeBackupRequest(
        namespace=args.namespace,
        deployment=args.deployment,
        manager_container=args.manager_container,
        backup_root=args.backup_root,
        target_version=args.target_version,
        upgrade_drill=args.upgrade_drill,
        existing_backup=args.existing_backup,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the guarded backup command and print its remote evidence path.

    Args:
        argv: Optional command arguments; defaults to the process arguments.

    Returns:
        Zero on a verified bundle and clone drill, otherwise one.
    """

    try:
        backup_dir, summary = _create_upgrade_backup(_parse_args(argv))
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ThingsBoard upgrade backup failed: {exc}", file=sys.stderr)
        return 1
    print(summary, end="" if summary.endswith("\n") else "\n")
    print(f"Verified backup bundle: {backup_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
