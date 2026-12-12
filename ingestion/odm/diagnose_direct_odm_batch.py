#!/usr/bin/env python3
"""Submit one failed node-local ODM entry to an isolated diagnostic prefix."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from ingestion.odm.direct_odm_batch_diagnostics import diagnose_failed_local_odm_entry
from ingestion.kubernetes import kubectl_batch_api


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Read the exact failed dataset, matching preflight token, and audit location."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", required=True, help="Current approval manifest snapshot."
    )
    parser.add_argument("--report-root", required=True, help="Root for the submission audit.")
    parser.add_argument("--dataset-id", required=True, help="Exact failed dataset ID.")
    parser.add_argument(
        "--retry-token", required=True, help="Token used by its successful metadata preflight."
    )
    parser.add_argument("--reason", required=True, help="Reason for this isolated diagnostic.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Submit the private diagnostic and print its Job name and output prefix."""

    args = parse_args(argv)
    result = diagnose_failed_local_odm_entry(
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
