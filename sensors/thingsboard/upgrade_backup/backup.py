#!/usr/bin/env python3
"""Execute the guarded ThingsBoard pre-upgrade backup and clone drill.

Pure request validation and live-resource selection belong to
:mod:`sensors.thingsboard.upgrade_backup.policy`; Kubernetes and remote-helper
transport belong to :mod:`sensors.thingsboard.upgrade_backup.kubernetes_io`. This
command owns backup sequencing, output, and CLI orchestration.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from sensors.thingsboard.upgrade_backup import policy as _backup_policy
from sensors.thingsboard.upgrade_backup import kubernetes_io as _kubernetes
from common.io.kubectl import KubectlError
from common.values.time_helpers import utc_now_compact

_HELPER_DIR = Path(__file__).resolve().parent
_BACKUP_HELPER = _HELPER_DIR / "backup_remote.sh"
_DRILL_HELPER = _HELPER_DIR / "drill_remote.sh"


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
        KubectlError: If a local or remote command exits unsuccessfully.
        ValueError: If request or live Kubernetes safety policy fails.
        json.JSONDecodeError: If kubectl emits invalid JSON.
    """

    request = _backup_policy.validate_upgrade_backup_request(request)
    deployment = _kubernetes.kubectl_json(
        request.namespace,
        "get",
        f"deployment/{request.deployment}",
    )
    selector = f"app={request.deployment}"
    pods = _kubernetes.kubectl_json(request.namespace, "get", "pods", "-l", selector)
    pod_name = _backup_policy.select_ready_upgrade_pod(pods)
    if request.existing_backup:
        backup_dir = request.existing_backup
        summary = ""
    else:
        stamp = utc_now_compact()
        backup_dir = f"{request.backup_root}/{stamp}"
        summary = _kubernetes.run_remote_helper(request, pod_name, _BACKUP_HELPER, backup_dir)

        resources = _backup_policy.upgrade_backup_snapshot_resources(deployment)
        _kubernetes.snapshot_kubernetes_resources(
            request,
            pod_name,
            resources,
            backup_dir,
        )
        _kubernetes.run_remote_helper(
            request, pod_name, _BACKUP_HELPER, "--finalize", backup_dir
        )

    if request.upgrade_drill:
        summary += _kubernetes.run_remote_helper(
            request,
            pod_name,
            _DRILL_HELPER,
            backup_dir,
            request.target_version,
        )
        _kubernetes.run_remote_helper(
            request, pod_name, _BACKUP_HELPER, "--finalize", backup_dir
        )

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
    except KubectlError as exc:
        stderr = (exc.stderr or "").strip()
        message = f"ThingsBoard upgrade backup failed ({exc.returncode}): {stderr}"
        print(message, file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"ThingsBoard upgrade backup failed: {exc}", file=sys.stderr)
        return 1
    print(summary, end="" if summary.endswith("\n") else "\n")
    print(f"Verified backup bundle: {backup_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
