"""Report-driven local actions for the backup pre-upload reconcile workflow.

This module translates sorting and mismatch reports into canonical local moves. It owns report
interpretation and plan application while delegating subprocess, URI, and path mechanics to
``preupload_reconcile_runtime``. Quarantine is reserved for conflicts and unsafe report rows.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from pathlib import PurePosixPath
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
    remove_local_duplicate,
    relative_key_under_prefix,
    run_command,
    same_file_contents,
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


def reconcile_processed_unsorted_sources(
    copy_report: Path,
    *,
    local_root: Path,
    quarantine_root: Path,
    conflict_quarantine_root: Path,
    s3_prefix: str,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner | None = None,
) -> list[MoveResult]:
    """Mirror verified processed sources into local sorted storage.

    Args:
        copy_report: Sorting copy/move report containing source object keys.
        local_root: Local upload root corresponding to the report prefix.
        quarantine_root: Base quarantine root whose historical copies are also drained.
        conflict_quarantine_root: Timestamped root for malformed or conflicting sources.
        s3_prefix: S3 prefix corresponding to ``local_root``.
        dry_run: Whether to pass rclone's dry-run flag and leave files in place.
        rclone_bin: Executable used for local moves.
        runner: Optional command runner used by tests or embedding callers.

    Returns:
        One audit result per local move, duplicate cleanup, conflict, or missing source.
    """

    command_runner = runner or run_command
    payload = json.loads(copy_report.read_text(encoding="utf-8"))
    operations_by_source: dict[str, list[Mapping[str, object]]] = {}
    for operation in payload.get("operations") or []:
        if not isinstance(operation, Mapping):
            continue
        if operation.get("status") not in {"copied", "moved"}:
            continue
        source_key = str(operation.get("source_key") or "").strip("/")
        relative = relative_key_under_prefix(source_key, s3_prefix)
        if not relative or not relative.startswith("_unsorted/"):
            continue
        if _safe_relative_path(relative) is None:
            continue
        operations_by_source.setdefault(relative, []).append(operation)

    rows: list[MoveResult] = []
    for relative, operations in operations_by_source.items():
        candidates = _local_reconcile_candidates(local_root, quarantine_root, relative)
        handled_source = False
        seen_destinations: set[Path] = set()
        for operation in operations:
            destination_relative = _sorted_destination_relative_path(
                str(operation.get("destination_key") or ""),
                s3_prefix=s3_prefix,
            )
            if destination_relative is None:
                candidate = candidates.pop(0) if candidates else None
                if candidate is not None:
                    rows.append(
                        move_local_path(
                            candidate,
                            unique_path(conflict_quarantine_root / relative),
                            dry_run=dry_run,
                            rclone_bin=rclone_bin,
                            runner=command_runner,
                            reason=(
                                "processed source quarantined because the copy report has no "
                                "safe sorted destination"
                            ),
                        )
                    )
                    handled_source = True
                else:
                    rows.append(
                        MoveResult(
                            "already_reconciled" if handled_source else "missing",
                            str(local_root / relative),
                            "",
                            "processed source has no safe sorted destination",
                        )
                    )
                continue

            destination = local_root / destination_relative
            if destination in seen_destinations:
                continue
            seen_destinations.add(destination)
            candidate = candidates.pop(0) if candidates else None
            if candidate is None:
                if destination.exists():
                    action = "already_reconciled"
                    reason = (
                        "canonical local destination already exists and the processed source "
                        "is absent"
                    )
                else:
                    action = "already_reconciled" if handled_source else "missing"
                    reason = "processed source already reconciled or not present locally"
                rows.append(
                    MoveResult(
                        action,
                        str(local_root / relative),
                        str(destination),
                        reason,
                    )
                )
                continue
            if destination.exists():
                if same_file_contents(candidate, destination):
                    rows.append(
                        remove_local_duplicate(
                            candidate,
                            destination,
                            dry_run=dry_run,
                            reason=(
                                "processed source is byte-identical to its canonical local "
                                "destination"
                            ),
                        )
                    )
                    if not dry_run:
                        rows.extend(
                            _remove_identical_quarantine_duplicates(
                                candidates,
                                destination,
                            )
                        )
                        candidates = [path for path in candidates if path.exists()]
                else:
                    rows.append(
                        move_local_path(
                            candidate,
                            unique_path(conflict_quarantine_root / relative),
                            dry_run=dry_run,
                            rclone_bin=rclone_bin,
                            runner=command_runner,
                            reason=(
                                "processed source quarantined because the canonical local "
                                "destination differs"
                            ),
                        )
                    )
                handled_source = True
                continue
            rows.append(
                move_local_path(
                    candidate,
                    destination,
                    dry_run=dry_run,
                    rclone_bin=rclone_bin,
                    runner=command_runner,
                    reason=(
                        "processed source moved to its reported canonical local destination"
                    ),
                )
            )
            handled_source = True
            if not dry_run and destination.exists():
                rows.extend(
                    _remove_identical_quarantine_duplicates(
                        candidates,
                        destination,
                    )
                )
                candidates = [path for path in candidates if path.exists()]
    if not dry_run:
        prune_empty_directories(quarantine_root)
        prune_empty_directories(local_root / "_unsorted")
    return rows


def _local_reconcile_candidates(
    local_root: Path,
    quarantine_root: Path,
    relative: str,
) -> list[Path]:
    """Return current and historical local copies for one processed source."""

    relative_path = _safe_relative_path(relative)
    if relative_path is None:
        return []
    candidates: list[Path] = []
    source = local_root / relative_path
    if source.exists():
        candidates.append(source)
    if quarantine_root.is_dir():
        pattern = f"*/{relative}"
        candidates.extend(
            path
            for path in sorted(quarantine_root.glob(pattern))
            if path.is_file() and path not in candidates
        )
    return candidates


def _remove_identical_quarantine_duplicates(
    candidates: Sequence[Path],
    destination: Path,
) -> list[MoveResult]:
    """Remove historical quarantine copies after canonical bytes are present."""

    rows: list[MoveResult] = []
    for candidate in candidates:
        if candidate.exists() and same_file_contents(candidate, destination):
            rows.append(
                remove_local_duplicate(
                    candidate,
                    destination,
                    dry_run=False,
                    reason="historical quarantine copy is byte-identical to canonical storage",
                )
            )
    return rows


def _safe_relative_path(relative: str) -> Path | None:
    """Convert a report-relative POSIX path while rejecting traversal."""

    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        return None
    return Path(*path.parts)


def _sorted_destination_relative_path(
    destination_key: str,
    *,
    s3_prefix: str,
) -> Path | None:
    """Return a safe local path for an operational sorted destination key."""

    relative = relative_key_under_prefix(destination_key.strip("/"), s3_prefix)
    if not relative or not relative.startswith("_sorted_data/BLOCKS/"):
        return None
    return _safe_relative_path(relative)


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
    if not dry_run:
        prune_empty_directories(sorted_root)
    return rows


__all__ = [
    "apply_sorted_move_plans_with_rclone",
    "fetch_report",
    "reconcile_processed_unsorted_sources",
    "reconcile_sorted_prefix_moves",
]
