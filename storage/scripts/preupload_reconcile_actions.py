"""Report-driven local actions for the backup pre-upload reconcile workflow.

This module translates sorting and mismatch reports into quarantine-first local moves. It owns
report interpretation and plan application while delegating subprocess, URI, and path mechanics
to ``preupload_reconcile_runtime``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
import sys

from align_local_sorted_to_s3_inventory import list_local_entries
from align_local_sorted_to_s3_planning import (
    MovePlan,
    action_counts,
    plan_prefix_alignment,
    write_plan_csv,
)
from align_local_sorted_to_s3_report import load_prefix_moves_from_report
from preupload_reconcile_runtime import (
    CommandRunner,
    MoveResult,
    is_remote_uri,
    move_local_path,
    normalize_report_uri,
    prune_empty_directories,
    relative_key_under_prefix,
    run_command,
    unique_path,
)


def fetch_report(
    uri: str,
    destination: Path,
    *,
    required: bool,
    rclone_bin: str,
) -> Path | None:
    """Fetch a local or remote report artifact for one reconcile run.

    Args:
        uri: Local path, rclone URI, or ``s3://`` URI to fetch.
        destination: Work-directory path for a remote report copy.
        required: Whether missing or failed fetches should raise an error.
        rclone_bin: Executable used for remote copies.

    Returns:
        A readable report path, or ``None`` for an unavailable optional report.

    Raises:
        RuntimeError: If a required remote fetch fails or produces no file.
    """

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
    """Move locally retained processed unsorted source files into quarantine.

    Args:
        copy_report: Sorting copy/move report containing source object keys.
        local_root: Local upload root corresponding to the report prefix.
        quarantine_root: Timestamped root where retained sources are moved.
        s3_prefix: S3 prefix corresponding to ``local_root``.
        dry_run: Whether to pass rclone's dry-run flag and leave files in place.
        rclone_bin: Executable used for local moves.
        runner: Optional command runner used by tests or embedding callers.

    Returns:
        One audit result per copied or moved source found in the local tree.
    """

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
    """Apply sorted-prefix correction plans to the local backup tree.

    Args:
        mismatch_report: Applied sorted-media mismatch report.
        local_root: Local upload root containing ``_sorted_data/BLOCKS``.
        quarantine_root: Timestamped root for destination conflicts.
        bucket: S3 bucket used by the mismatch report.
        s3_prefix: S3 upload prefix corresponding to ``local_root``.
        plan_csv: Audit CSV path for the generated local alignment plan.
        dry_run: Whether to plan moves without changing local files.
        rclone_bin: Executable used for local moves.
        runner: Optional command runner used by tests or embedding callers.

    Returns:
        Move results and action counts for the applied prefix plan.
    """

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
    """Execute sorted move plans with rclone local-to-local moves.

    Args:
        plans: Prefix-alignment plans to apply.
        sorted_root: Local ``BLOCKS`` directory used for relative conflict paths.
        quarantine_root: Root for sources whose canonical destination already exists.
        dry_run: Whether to pass rclone's dry-run flag.
        rclone_bin: Executable used for local moves.
        runner: Optional command runner used by tests or embedding callers.

    Returns:
        Audit rows for each move, conflict quarantine, or missing source.
    """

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


__all__ = [
    "apply_sorted_move_plans_with_rclone",
    "fetch_report",
    "quarantine_processed_unsorted_sources",
    "reconcile_sorted_prefix_moves",
]
