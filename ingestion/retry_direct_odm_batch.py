#!/usr/bin/env python3
"""Prepare orientation evidence or submit one explicit direct-ODM processor retry.

Example:
    PYTHONPATH=mcp/src ./.venv/bin/python -m ingestion.retry_direct_odm_batch \
      --manifest ~/mnt/map-dagster-reports/direct-odm-batch-approval.json \
      --report-root ~/mnt/map-dagster-reports \
      --dataset-id drone-multispectral-20251216-h4-dji-202512161333-007 \
      --retry-token gdal-toolchain-20260721 \
      --reason pinned-gdal-toolchain-after-missing-gdalbuildvrt
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from typing import Any

from ingestion.direct_odm_batch_retries import retry_failed_direct_odm_entry
from ingestion.direct_odm_preflight_retries import preflight_failed_direct_odm_entry
from k8s.kubectl_job_commands import run_kubectl_job_create, run_kubectl_job_get


class _KubectlApiError(RuntimeError):
    """Expose a Kubernetes-style status code to the direct retry owner."""

    def __init__(self, status: int, message: str) -> None:
        """Store the normalized Kubernetes status and operator-visible message.

        Args:
            status: Kubernetes-style HTTP status code.
            message: Failure detail returned by ``kubectl``.
        """

        super().__init__(message)
        self.status = status


class _KubectlBatchApi:
    """Minimal BatchV1Api adapter for local operators without the Kubernetes Python package."""

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, Any]:
        """Read one Job JSON document through the configured ``kubectl`` context.

        Args:
            name: Kubernetes Job name to query.
            namespace: Namespace containing the Job.

        Returns:
            Decoded Kubernetes Job object.

        Raises:
            _KubectlApiError: If ``kubectl get job`` exits nonzero.
        """

        result = run_kubectl_job_get(namespace, name)
        if result.returncode:
            raise _kubectl_error(result.stderr)
        return json.loads(result.stdout)

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        """Create one rendered Job through the configured ``kubectl`` context.

        Args:
            namespace: Namespace where the Job should be created.
            body: Rendered Kubernetes Job manifest.

        Raises:
            _KubectlApiError: If ``kubectl create`` exits nonzero.
        """

        result = run_kubectl_job_create(namespace, body)
        if result.returncode:
            raise _kubectl_error(result.stderr)


def _kubectl_error(stderr: str) -> _KubectlApiError:
    """Normalize a ``kubectl`` failure to the retry owner's status protocol.

    Args:
        stderr: Standard-error text returned by a failed ``kubectl`` command.

    Returns:
        Error with the status semantics expected by direct-ODM Kubernetes transport.
    """

    message = stderr.strip() or "kubectl Batch API request failed"
    lowered = message.lower()
    if "notfound" in lowered or "not found" in lowered:
        status = 404
    elif "alreadyexists" in lowered or "already exists" in lowered:
        status = 409
    else:
        status = 1
    return _KubectlApiError(status, message)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse one failed batch entry and its requested operator action.

    Args:
        argv: Optional command-line arguments. Defaults to process arguments.

    Returns:
        Parsed manifest location, report root, candidate ID, action, and reason.
    """

    parser = argparse.ArgumentParser(
        description="Preflight or retry one failed direct-ODM entry."
    )
    parser.add_argument(
        "--manifest", required=True, help="Durable direct-ODM approval manifest."
    )
    parser.add_argument("--report-root", required=True, help="Root for durable retry audits.")
    parser.add_argument(
        "--dataset-id", required=True, help="Exactly one failed candidate dataset ID."
    )
    parser.add_argument(
        "--retry-token",
        required=True,
        help="Unique token shared by the preflight and processor retry.",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Check a failed entry with the versioned low-resource metadata Job.",
    )
    parser.add_argument(
        "--exclude-node",
        help="Keep a preflight off this Kubernetes node after a node failure.",
    )
    parser.add_argument(
        "--reason", required=True, help="Observed failure cause and applied remedy."
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Submit a metadata preflight or processor retry and print its state as JSON.

    Args:
        argv: Optional command-line arguments. Defaults to process arguments.

    Returns:
        Zero after the direct retry owner persists the selected Job and audit record.
    """

    args = parse_args(argv)
    if args.exclude_node is not None and not args.preflight_only:
        raise ValueError("--exclude-node requires --preflight-only")
    if args.preflight_only:
        result = preflight_failed_direct_odm_entry(
            approval_manifest_path=args.manifest,
            report_root=args.report_root,
            dataset_id=args.dataset_id,
            retry_token=args.retry_token,
            reason=args.reason,
            excluded_node=args.exclude_node,
            batch_api=_KubectlBatchApi(),
        )
    else:
        result = retry_failed_direct_odm_entry(
            approval_manifest_path=args.manifest,
            report_root=args.report_root,
            dataset_id=args.dataset_id,
            retry_token=args.retry_token,
            reason=args.reason,
            batch_api=_KubectlBatchApi(),
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
