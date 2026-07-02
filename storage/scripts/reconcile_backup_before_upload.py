#!/usr/bin/env python3
"""Reconcile the backup Mac mirror before uploading it to S3.

The backup Mac keeps a local ``IHV-UPLOAD`` tree that is later uploaded to S3. When Dagster
sorts or corrects objects directly in S3, the old local paths can re-upload stale duplicates.
This helper runs before the upload and uses rclone, not mounted S3 paths, to fetch the latest
operation reports and move stale local files into a local quarantine.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from align_local_sorted_to_s3_inventory import list_local_entries  # noqa: E402
from align_local_sorted_to_s3_planning import (  # noqa: E402
    MovePlan,
    action_counts,
    plan_prefix_alignment,
    write_plan_csv,
)
from align_local_sorted_to_s3_report import (  # noqa: E402
    load_prefix_moves_from_report,
)


CommandRunner = Callable[[Sequence[str]], None]
DEFAULT_LOCAL_ROOT = "/Volumes/ihv-cenic-nvme/IHV-UPLOAD"
DEFAULT_BUCKET = "ihv-cenic"
DEFAULT_PREFIX = "IHV_UPLOAD"
REPORTS_SUFFIX = "_dagster_artifacts/map-ingestion/reports"


@dataclass(frozen=True)
class MoveResult:
    """One local reconcile action written to the audit report."""

    action: str
    source: str
    destination: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-serializable row."""

        return {
            "action": self.action,
            "source": self.source,
            "destination": self.destination,
            "reason": self.reason,
        }


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse CLI options."""

    env = os.environ
    local_root = Path(env.get("LOCAL_DIR", DEFAULT_LOCAL_ROOT)).expanduser()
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
    parser.add_argument("--quarantine-root", default=str(quarantine_root))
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
        help="Fail when expected report artifacts cannot be fetched.",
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
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pre-upload reconcile."""

    args = parse_args(argv or sys.argv[1:])
    local_root = Path(args.local_root).expanduser()
    if not local_root.is_dir():
        print(f"ERROR: local upload root not found: {local_root}", file=sys.stderr)
        return 2

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    work_dir = Path(args.work_dir).expanduser()
    report_dir = work_dir / "reports" / stamp
    report_dir.mkdir(parents=True, exist_ok=True)
    quarantine_root = Path(args.quarantine_root).expanduser() / stamp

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
            required=False,
            rclone_bin=args.rclone_bin,
        )

    results: list[MoveResult] = []
    if copy_report is not None:
        results.extend(
            quarantine_processed_unsorted_sources(
                copy_report,
                local_root=local_root,
                quarantine_root=quarantine_root,
                s3_prefix=str(args.s3_prefix).strip("/"),
                dry_run=args.dry_run,
                rclone_bin=args.rclone_bin,
            )
        )
    elif args.required:
        return 3

    sorted_plan_counts: dict[str, int] = {}
    sorted_plan_csv = report_dir / "local-sorted-prefix-alignment-plan.csv"
    if mismatch_report is not None:
        sorted_results, sorted_plan_counts = reconcile_sorted_prefix_moves(
            mismatch_report,
            local_root=local_root,
            quarantine_root=quarantine_root,
            bucket=args.s3_bucket,
            s3_prefix=str(args.s3_prefix).strip("/"),
            plan_csv=sorted_plan_csv,
            dry_run=args.dry_run,
            rclone_bin=args.rclone_bin,
        )
        results.extend(sorted_results)

    summary = dict(Counter(row.action for row in results))
    audit = {
        "dry_run": args.dry_run,
        "local_root": str(local_root),
        "quarantine_root": str(quarantine_root),
        "copy_report": str(copy_report or ""),
        "sorted_mismatch_report": str(mismatch_report or ""),
        "sorted_plan_csv": str(sorted_plan_csv if sorted_plan_csv.exists() else ""),
        "sorted_plan_counts": sorted_plan_counts,
        "summary": summary,
        "moves": [row.to_dict() for row in results],
    }
    audit_path = report_dir / "preupload-reconcile-report.json"
    audit_path.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Pre-upload reconcile report: {audit_path}")
    print("Summary: " + ", ".join(f"{k}={v}" for k, v in sorted(summary.items())))
    if args.dry_run:
        print("Dry run only; no local files were moved.")
    return 0


def fetch_report(
    uri: str,
    destination: Path,
    *,
    required: bool,
    rclone_bin: str,
) -> Path | None:
    """Fetch a report artifact through rclone or return a local path."""

    if not uri:
        return None
    source = normalize_report_uri(uri)
    if is_remote_uri(source):
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()
        try:
            run_command([rclone_bin, "copyto", source, str(destination)])
        except RuntimeError:
            if required:
                raise
            print(f"WARNING: could not fetch optional report: {source}", file=sys.stderr)
            return None
        if destination.exists():
            return destination
        if required:
            raise RuntimeError(f"required report was not fetched: {source}")
        print(f"WARNING: optional report not found: {source}", file=sys.stderr)
        return None
    path = Path(source).expanduser()
    if path.exists():
        return path
    if required:
        raise RuntimeError(f"required report not found: {path}")
    return None


def quarantine_processed_unsorted_sources(
    copy_report: Path,
    *,
    local_root: Path,
    quarantine_root: Path,
    s3_prefix: str,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner | None = None,
) -> list[MoveResult]:
    """Move locally retained processed unsorted source files into quarantine."""

    command_runner = runner or run_command
    payload = json.loads(copy_report.read_text(encoding="utf-8"))
    rows: list[MoveResult] = []
    seen: set[str] = set()
    for operation in payload.get("operations") or []:
        if not isinstance(operation, Mapping):
            continue
        if operation.get("status") not in {"copied", "moved"}:
            continue
        source_key = str(operation.get("source_key") or "").strip("/")
        relative = relative_key_under_prefix(source_key, s3_prefix)
        if not relative or not relative.startswith("_unsorted/") or relative in seen:
            continue
        seen.add(relative)
        source = local_root / relative
        destination = unique_path(quarantine_root / relative)
        rows.append(
            move_local_path(
                source,
                destination,
                dry_run=dry_run,
                rclone_bin=rclone_bin,
                runner=command_runner,
                reason="processed unsorted source from sorting copy report",
            )
        )
    return rows


def reconcile_sorted_prefix_moves(
    mismatch_report: Path,
    *,
    local_root: Path,
    quarantine_root: Path,
    bucket: str,
    s3_prefix: str,
    plan_csv: Path,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner | None = None,
) -> tuple[list[MoveResult], dict[str, int]]:
    """Apply sorted-prefix correction plans to the local backup tree."""

    command_runner = runner or run_command
    sorted_root = local_root / "_sorted_data" / "BLOCKS"
    if not sorted_root.is_dir():
        return [], {}
    root_prefix = "/".join(part for part in [s3_prefix, "_sorted_data/BLOCKS"] if part)
    prefix_moves = load_prefix_moves_from_report(
        mismatch_report,
        bucket=bucket,
        root_prefix=root_prefix,
    )
    if not prefix_moves:
        return [], {}
    plans = plan_prefix_alignment(
        sorted_root,
        list_local_entries(sorted_root, include_hidden=False),
        prefix_moves,
    )
    write_plan_csv(plan_csv, plans)
    return (
        apply_sorted_move_plans_with_rclone(
            plans,
            sorted_root=sorted_root,
            quarantine_root=quarantine_root / "_sorted_data" / "BLOCKS",
            dry_run=dry_run,
            rclone_bin=rclone_bin,
            runner=command_runner,
        ),
        action_counts(plans),
    )


def apply_sorted_move_plans_with_rclone(
    plans: Sequence[MovePlan],
    *,
    sorted_root: Path,
    quarantine_root: Path,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner | None = None,
) -> list[MoveResult]:
    """Execute sorted move plans with rclone local-to-local moves."""

    command_runner = runner or run_command
    rows: list[MoveResult] = []
    for plan in plans:
        if plan.action != "move" or plan.destination is None:
            continue
        destination = plan.destination
        if destination.exists():
            relative = plan.source.relative_to(sorted_root)
            destination = unique_path(quarantine_root / relative)
            reason = "sorted prefix source quarantined because destination already exists"
        else:
            reason = plan.reason
        rows.append(
            move_local_path(
                plan.source,
                destination,
                dry_run=dry_run,
                rclone_bin=rclone_bin,
                runner=command_runner,
                reason=reason,
            )
        )
    prune_empty_directories(sorted_root)
    return rows


def move_local_path(
    source: Path,
    destination: Path,
    *,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner,
    reason: str,
) -> MoveResult:
    """Move one local path with rclone, or record why it could not be moved."""

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [rclone_bin, "moveto", str(source), str(destination)]
    if dry_run:
        command.append("--dry-run")
    runner(command)
    return MoveResult("dry_run" if dry_run else "moved", str(source), str(destination), reason)


def run_command(command: Sequence[str]) -> None:
    """Run a subprocess command with inherited environment."""

    env = rclone_env(os.environ)
    result = subprocess.run(command, check=False, text=True, env=env)
    if result.returncode != 0:
        raise RuntimeError(f"command failed with exit {result.returncode}: {command}")


def rclone_env(base: Mapping[str, str]) -> dict[str, str]:
    """Return environment defaults for rclone's ephemeral S3 backend."""

    env = dict(base)
    env.setdefault("RCLONE_S3_PROVIDER", "Ceph")
    env.setdefault("RCLONE_S3_ENV_AUTH", "true")
    endpoint = env.get("S3_ENDPOINT_URL")
    if endpoint:
        env.setdefault("RCLONE_S3_ENDPOINT", endpoint)
    return env


def normalize_report_uri(uri: str) -> str:
    """Normalize ``s3://`` report URIs to rclone's ephemeral ``:s3:`` syntax."""

    value = uri.strip()
    if value.startswith("s3://"):
        bucket_and_key = value.removeprefix("s3://")
        return f":s3:{bucket_and_key}"
    return value


def rclone_s3_uri(bucket: str, key: str) -> str:
    """Return an rclone S3 backend URI."""

    return f":s3:{bucket}/{key.strip('/')}"


def is_remote_uri(uri: str) -> bool:
    """Return whether a path is an rclone remote URI."""

    return uri.startswith(":") or ":" in uri.split("/", 1)[0]


def relative_key_under_prefix(source_key: str, s3_prefix: str) -> str | None:
    """Return a source key relative to the upload root prefix."""

    clean_prefix = s3_prefix.strip("/")
    clean_key = source_key.strip("/")
    if clean_prefix:
        prefix = f"{clean_prefix}/"
        if not clean_key.startswith(prefix):
            return None
        return clean_key[len(prefix) :]
    return clean_key


def unique_path(path: Path) -> Path:
    """Return a non-existing path by adding a numeric suffix when needed."""

    if not path.exists():
        return path
    for index in range(1, 10_000):
        candidate = path.with_name(f"{path.name}.conflict-{index:03d}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"could not allocate unique quarantine path for {path}")


def prune_empty_directories(root: Path) -> None:
    """Remove empty directories after local reconcile moves."""

    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass


__all__ = [
    "MoveResult",
    "apply_sorted_move_plans_with_rclone",
    "fetch_report",
    "quarantine_processed_unsorted_sources",
    "reconcile_sorted_prefix_moves",
    "relative_key_under_prefix",
    "rclone_env",
]


if __name__ == "__main__":
    raise SystemExit(main())
