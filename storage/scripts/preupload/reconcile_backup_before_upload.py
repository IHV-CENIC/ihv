#!/usr/bin/env python3
"""Reconcile the backup Mac mirror before uploading it to S3.

The backup Mac keeps a local ``IHV-UPLOAD`` tree that is later uploaded to S3. When Dagster
sorts or corrects objects directly in S3, old local paths can re-upload stale duplicates. This
CLI coordinates report fetching, composes validated processed-source plans with their direct
execution owner, and runs sorted-prefix reconciliation while candidate inventory, mutation,
and rclone mechanics remain in focused sibling modules. A verified duplicate moves into a
stamped holding folder beside the upload tree. The CLI never deletes it.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Sequence
import os
from pathlib import Path
import sys

from common.io.json_helpers import write_json
from common.values.time_helpers import utc_now_compact, utc_now_iso
from storage.scripts.nightly_upload.upload_baseline_carry import carry_baselines
from storage.scripts.nightly_upload.upload_baseline_plan import BaselineCarryRequest

from storage.scripts.preupload import (
    preupload_reconcile_unsorted_execution as _unsorted_execution,
)
from storage.scripts.preupload import preupload_reconcile_unsorted_report as _unsorted_report
from storage.scripts.preupload.preupload_reconcile_reports import fetch_report
from storage.scripts.preupload.preupload_report_history import share_unchanged_report
from storage.scripts.preupload.preupload_reconcile_local import MoveResult
from storage.scripts.preupload.preupload_reconcile_rclone import rclone_s3_uri
from storage.scripts.preupload.preupload_reconcile_sorted import reconcile_sorted_prefix_moves


DEFAULT_LOCAL_ROOT = "/Volumes/ihv-studio-ext/IHV-UPLOAD"
DEFAULT_BUCKET = "ihv-cenic"
DEFAULT_PREFIX = "IHV_UPLOAD"
REPORTS_SUFFIX = "_dagster_artifacts/map-ingestion/reports"


def _log_stage(stage: str, status: str) -> None:
    """Emit one immediately flushed reconcile stage timestamp."""

    print(
        f"Pre-upload reconcile stage: {stage} {status} at {utc_now_iso()}",
        file=sys.stderr,
        flush=True,
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options and environment-backed reconcile defaults.

    Args:
        argv: Command-line arguments without the executable name. ``None`` uses ``sys.argv``.

    Returns:
        Parsed local paths, report sources, execution flags, and rclone settings.
    """

    env = os.environ
    local_root = Path(env.get("LOCAL_DIR", DEFAULT_LOCAL_ROOT)).expanduser()
    sorted_local_dir = Path(
        env.get("SORTED_LOCAL_DIR", str(local_root.parent / "IHV" / "SORTED"))
    ).expanduser()
    sorted_root = sorted_local_dir / "BLOCKS"
    s3_bucket = env.get("S3_BUCKET", DEFAULT_BUCKET)
    s3_prefix = env.get("S3_PREFIX", DEFAULT_PREFIX).strip("/")
    reports_prefix = env.get(
        "MAP_DAGSTER_REPORTS_PREFIX",
        "/".join(part for part in [s3_prefix, REPORTS_SUFFIX] if part),
    ).strip("/")
    work_dir = Path(
        env.get(
            "PREUPLOAD_RECONCILE_WORK_DIR",
            str(local_root.parent / ".ihv-preupload-reconcile"),
        )
    ).expanduser()
    quarantine_root = Path(
        env.get(
            "PREUPLOAD_RECONCILE_QUARANTINE_ROOT",
            str(local_root.parent / "IHV-UPLOAD-QUARANTINE"),
        )
    ).expanduser()
    hold_root = Path(
        env.get("PREUPLOAD_RECONCILE_HOLD_ROOT", str(local_root.parent / "IHV-UPLOAD-HOLD"))
    ).expanduser()
    copy_report_uri = env.get(
        "SORTING_COPY_REPORT_URI",
        rclone_s3_uri(s3_bucket, f"{reports_prefix}/sorting-copy-report.json"),
    )
    mismatch_report_uri = env.get(
        "SORTED_MISMATCH_REPORT_URI",
        rclone_s3_uri(
            s3_bucket,
            f"{reports_prefix}/sorted-media-mismatch-apply-report.json",
        ),
    )
    dry_run_default = env.get("PREUPLOAD_RECONCILE_DRY_RUN", env.get("DRY_RUN", "0"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-root", default=str(local_root))
    parser.add_argument("--sorted-root", default=str(sorted_root))
    parser.add_argument("--quarantine-root", default=str(quarantine_root))
    parser.add_argument(
        "--hold-root",
        default=str(hold_root),
        help="Folder on the same volume that receives verified duplicates.",
    )
    parser.add_argument("--work-dir", default=str(work_dir))
    parser.add_argument("--s3-bucket", default=s3_bucket)
    parser.add_argument("--s3-prefix", default=s3_prefix)
    parser.add_argument("--copy-report-uri", default=copy_report_uri)
    parser.add_argument("--sorted-mismatch-report-uri", default=mismatch_report_uri)
    parser.add_argument("--rclone-bin", default=env.get("RCLONE_BIN", "rclone"))
    parser.add_argument(
        "--required",
        action="store_true",
        default=env.get("PREUPLOAD_RECONCILE_REQUIRED", "0") == "1",
        help="Fail when the sorting-copy report cannot be fetched.",
    )
    parser.add_argument(
        "--require-sorted-alignment",
        action="store_true",
        default=env.get(
            "PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED",
            "0",
        )
        == "1",
        help="Require the sorted-prefix alignment report independently of the copy report.",
    )
    parser.add_argument(
        "--skip-sorted-alignment",
        action="store_true",
        default=env.get("PREUPLOAD_RECONCILE_SKIP_SORTED_ALIGNMENT", "0") == "1",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=dry_run_default == "1",
        help="Print and audit planned rclone moves without changing local files.",
    )
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    if args.skip_sorted_alignment and args.require_sorted_alignment:
        parser.error("--skip-sorted-alignment cannot be combined with required alignment")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Fetch current reports and reconcile the local backup tree before upload.

    Args:
        argv: Optional command-line arguments without the executable name.

    Returns:
        ``0`` when reconciliation completes, ``2`` when the local root is missing, or ``3``
        when a required copy report is unavailable.
    """

    args = parse_args(argv)
    local_root = Path(args.local_root).expanduser()
    sorted_root = Path(args.sorted_root).expanduser()
    if not local_root.is_dir():
        print(f"ERROR: local upload root not found: {local_root}", file=sys.stderr)
        return 2

    stamp = utc_now_compact()
    work_dir = Path(args.work_dir).expanduser()
    report_dir = work_dir / "reports" / stamp
    _log_stage("report-directory", "started")
    report_dir.mkdir(parents=True, exist_ok=True)
    _log_stage("report-directory", "completed")
    quarantine_base = Path(args.quarantine_root).expanduser()
    quarantine_root = quarantine_base / stamp
    hold_root = Path(args.hold_root).expanduser() / "reconcile" / stamp

    _log_stage("report-fetch", "started")
    try:
        copy_report = fetch_report(
            args.copy_report_uri,
            report_dir / "sorting-copy-report.json",
            required=args.required,
            rclone_bin=args.rclone_bin,
        )
        mismatch_report = None
        if not args.skip_sorted_alignment:
            mismatch_report = fetch_report(
                args.sorted_mismatch_report_uri,
                report_dir / "sorted-media-mismatch-apply-report.json",
                required=args.require_sorted_alignment,
                rclone_bin=args.rclone_bin,
            )
    except RuntimeError as exc:
        print(f"ERROR: pre-upload reconcile report unavailable: {exc}", file=sys.stderr)
        return 3
    _log_stage("report-fetch", "completed")
    # An unchanged report becomes a hard link to the last run's copy, so it is stored once.
    shared_reports = {
        report.name: str(earlier)
        for report in (copy_report, mismatch_report)
        if report is not None
        and report.parent == report_dir
        and (earlier := share_unchanged_report(report)) is not None
    }

    results: list[MoveResult] = []
    _log_stage("processed-unsorted", "started")
    if copy_report is not None:
        processed_unsorted_plans = _unsorted_report.load_processed_unsorted_plans(
            copy_report,
            s3_prefix=str(args.s3_prefix).strip("/"),
        )
        results.extend(
            _unsorted_execution.execute_processed_unsorted_plans(
                processed_unsorted_plans,
                _unsorted_execution.ProcessedUnsortedExecutionContext(
                    local_root=local_root,
                    sorted_root=sorted_root,
                    quarantine_root=quarantine_base,
                    conflict_quarantine_root=quarantine_root,
                    hold_root=hold_root,
                    dry_run=args.dry_run,
                    rclone_bin=args.rclone_bin,
                ),
            )
        )
    elif args.required:
        return 3
    _log_stage("processed-unsorted", "completed")

    sorted_plan_counts: dict[str, int] = {}
    sorted_plan_csv = report_dir / "local-sorted-prefix-alignment-plan.csv"
    _log_stage("sorted-alignment", "started")
    if mismatch_report is not None:
        sorted_results, sorted_plan_counts = reconcile_sorted_prefix_moves(
            mismatch_report,
            sorted_root=sorted_root,
            quarantine_root=quarantine_root,
            bucket=args.s3_bucket,
            plan_csv=sorted_plan_csv,
            dry_run=args.dry_run,
            rclone_bin=args.rclone_bin,
        )
        results.extend(sorted_results)
    _log_stage("sorted-alignment", "completed")

    baseline_carry = {}
    if copy_report is not None:
        _log_stage("baseline-carry", "started")
        baseline_carry = carry_baselines(
            BaselineCarryRequest(
                report=copy_report,
                local_root=local_root,
                sorted_root=sorted_root.parent,
                baseline_dir=Path.home() / "Library/Application Support/IHV/upload-baselines",
                endpoint=os.environ.get("S3_ENDPOINT_URL"),
                bucket=args.s3_bucket,
                upload_prefix=args.s3_prefix,
                sorted_prefix=os.environ.get("SORTED_S3_PREFIX", "IHV/SORTED"),
                audit_dir=report_dir / "baseline-carry",
                dry_run=args.dry_run,
            )
        )
        _log_stage("baseline-carry", "completed")

    summary = dict(Counter(row.action for row in results))
    audit = {
        "dry_run": args.dry_run,
        "local_root": str(local_root),
        "sorted_root": str(sorted_root),
        "quarantine_root": str(quarantine_root),
        "hold_root": str(hold_root),
        "copy_report": str(copy_report or ""),
        "sorted_mismatch_report": str(mismatch_report or ""),
        "shared_reports": shared_reports,
        "sorted_plan_csv": str(sorted_plan_csv if sorted_plan_csv.exists() else ""),
        "sorted_plan_counts": sorted_plan_counts,
        "baseline_carry": baseline_carry,
        "summary": summary,
        "moves": [row.to_dict() for row in results],
    }
    audit_path = report_dir / "preupload-reconcile-report.json"
    _log_stage("audit-write", "started")
    write_json(audit_path, audit, sort_keys=True)
    _log_stage("audit-write", "completed")
    print(f"Pre-upload reconcile report: {audit_path}")
    print("Summary: " + ", ".join(f"{k}={v}" for k, v in sorted(summary.items())))
    if args.dry_run:
        print("Dry run only; no local files were moved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
