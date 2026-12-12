#!/usr/bin/env python3
"""Prepare orientation evidence or submit one explicit direct-ODM processor retry.

Example:
    ./.venv/bin/python -m ingestion.odm.retry_direct_odm_batch \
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

from ingestion.odm.direct_odm_batch_retries import retry_failed_direct_odm_entry
from ingestion.odm.direct_odm_preflight_retries import preflight_failed_direct_odm_entry
from ingestion.kubernetes import kubectl_batch_api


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
            batch_api=kubectl_batch_api.KubectlBatchApi(),
        )
    else:
        result = retry_failed_direct_odm_entry(
            approval_manifest_path=args.manifest,
            report_root=args.report_root,
            dataset_id=args.dataset_id,
            retry_token=args.retry_token,
            reason=args.reason,
            batch_api=kubectl_batch_api.KubectlBatchApi(),
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
