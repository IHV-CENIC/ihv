"""Apply report-driven local sorted-prefix reconciliation before backup upload.

This module owns applied mismatch-report interpretation and local prefix-plan execution. It
uses the direct inventory, planning, report, and runtime helpers shared with the one-time
sorted-alignment workflow.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .align_local_sorted_to_s3_inventory import list_local_entries as _list_local_entries
from .align_local_sorted_to_s3_planning import MovePlan as _MovePlan
from .align_local_sorted_to_s3_planning import action_counts as _action_counts
from .align_local_sorted_to_s3_planning import plan_prefix_alignment as _plan_prefix_alignment
from .align_local_sorted_to_s3_planning import write_plan_csv as _write_plan_csv
from .align_local_sorted_to_s3_report import (
    load_prefix_moves_from_report as _load_prefix_moves_from_report,
)
from .preupload_reconcile_runtime import CommandRunner as _CommandRunner
from .preupload_reconcile_runtime import MoveResult as _MoveResult
from .preupload_reconcile_runtime import move_local_path as _move_local_path
from .preupload_reconcile_runtime import prune_empty_directories as _prune_empty_directories
from .preupload_reconcile_runtime import run_command as _run_command
from .preupload_reconcile_runtime import unique_path as _unique_path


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
    runner: _CommandRunner | None = None,
) -> tuple[list[_MoveResult], dict[str, int]]:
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

    command_runner = runner or _run_command
    sorted_root = local_root / "_sorted_data" / "BLOCKS"
    if not sorted_root.is_dir():
        return [], {}
    root_prefix = "/".join(part for part in [s3_prefix, "_sorted_data/BLOCKS"] if part)
    prefix_moves = _load_prefix_moves_from_report(
        mismatch_report,
        bucket=bucket,
        root_prefix=root_prefix,
    )
    if not prefix_moves:
        return [], {}
    plans = _plan_prefix_alignment(
        sorted_root,
        _list_local_entries(sorted_root, include_hidden=False),
        prefix_moves,
    )
    _write_plan_csv(plan_csv, plans)
    return (
        apply_sorted_move_plans_with_rclone(
            plans,
            sorted_root=sorted_root,
            quarantine_root=quarantine_root / "_sorted_data" / "BLOCKS",
            dry_run=dry_run,
            rclone_bin=rclone_bin,
            runner=command_runner,
        ),
        _action_counts(plans),
    )


def apply_sorted_move_plans_with_rclone(
    plans: Sequence[_MovePlan],
    *,
    sorted_root: Path,
    quarantine_root: Path,
    dry_run: bool,
    rclone_bin: str,
    runner: _CommandRunner | None = None,
) -> list[_MoveResult]:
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

    command_runner = runner or _run_command
    rows: list[_MoveResult] = []
    for plan in plans:
        if plan.action != "move" or plan.destination is None:
            continue
        destination = plan.destination
        if destination.exists():
            relative = plan.source.relative_to(sorted_root)
            destination = _unique_path(quarantine_root / relative)
            reason = "sorted prefix source quarantined because destination already exists"
        else:
            reason = plan.reason
        rows.append(
            _move_local_path(
                plan.source,
                destination,
                dry_run=dry_run,
                rclone_bin=rclone_bin,
                runner=command_runner,
                reason=reason,
            )
        )
    if not dry_run:
        _prune_empty_directories(sorted_root)
    return rows


__all__ = ["apply_sorted_move_plans_with_rclone", "reconcile_sorted_prefix_moves"]
