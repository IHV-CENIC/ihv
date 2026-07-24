"""Reconcile processed local ``_unsorted`` sources before the backup upload.

This module owns sorting-copy-report interpretation, canonical-destination decisions, and
quarantine cleanup. It delegates local move, duplicate comparison, and path mechanics to
``preupload_reconcile_runtime``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath

from .preupload_reconcile_runtime import CommandRunner as _CommandRunner
from .preupload_reconcile_runtime import MoveResult as _MoveResult
from .preupload_reconcile_runtime import move_local_path as _move_local_path
from .preupload_reconcile_runtime import prune_empty_directories as _prune_empty_directories
from .preupload_reconcile_runtime import (
    relative_key_under_prefix as _relative_key_under_prefix,
)
from .preupload_reconcile_runtime import remove_local_duplicate as _remove_local_duplicate
from .preupload_reconcile_runtime import run_command as _run_command
from .preupload_reconcile_runtime import same_file_contents as _same_file_contents
from .preupload_reconcile_runtime import unique_path as _unique_path


CANONICAL_SORTED_PREFIX = "IHV/SORTED/BLOCKS/"


def reconcile_processed_unsorted_sources(
    copy_report: Path,
    *,
    local_root: Path,
    sorted_root: Path,
    quarantine_root: Path,
    conflict_quarantine_root: Path,
    s3_prefix: str,
    dry_run: bool,
    rclone_bin: str,
    runner: _CommandRunner | None = None,
) -> list[_MoveResult]:
    """Mirror verified processed sources into local sorted storage.

    Args:
        copy_report: Sorting copy/move report containing source object keys.
        local_root: Local upload root corresponding to the report prefix.
        sorted_root: Canonical local sorted-media root kept outside ``local_root``.
        quarantine_root: Base quarantine root whose historical copies are also drained.
        conflict_quarantine_root: Timestamped root for malformed or conflicting sources.
        s3_prefix: S3 prefix corresponding to ``local_root``.
        dry_run: Whether to pass rclone's dry-run flag and leave files in place.
        rclone_bin: Executable used for local moves.
        runner: Optional command runner used by tests or embedding callers.

    Returns:
        One audit result per local move, duplicate cleanup, conflict, or missing source.
    """

    command_runner = runner or _run_command
    payload = json.loads(copy_report.read_text(encoding="utf-8"))
    operations_by_source: dict[str, list[Mapping[str, object]]] = {}
    for operation in payload.get("operations") or []:
        if not isinstance(operation, Mapping):
            continue
        if operation.get("status") not in {"copied", "moved"}:
            continue
        source_key = str(operation.get("source_key") or "").strip("/")
        relative = _relative_key_under_prefix(source_key, s3_prefix)
        if not relative or not relative.startswith("_unsorted/"):
            continue
        if _safe_relative_path(relative) is None:
            continue
        operations_by_source.setdefault(relative, []).append(operation)

    rows: list[_MoveResult] = []
    for relative, operations in operations_by_source.items():
        candidates = _local_reconcile_candidates(local_root, quarantine_root, relative)
        handled_source = False
        seen_destinations: set[Path] = set()
        for operation in operations:
            destination_relative = _sorted_destination_relative_path(
                str(operation.get("destination_key") or ""),
            )
            if destination_relative is None:
                candidate = candidates.pop(0) if candidates else None
                if candidate is not None:
                    rows.append(
                        _move_local_path(
                            candidate,
                            _unique_path(conflict_quarantine_root / relative),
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
                        _MoveResult(
                            "already_reconciled" if handled_source else "missing",
                            str(local_root / relative),
                            "",
                            "processed source has no safe sorted destination",
                        )
                    )
                continue

            destination = sorted_root / destination_relative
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
                    _MoveResult(
                        action,
                        str(local_root / relative),
                        str(destination),
                        reason,
                    )
                )
                continue
            if destination.exists():
                if _same_file_contents(candidate, destination):
                    rows.append(
                        _remove_local_duplicate(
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
                        _move_local_path(
                            candidate,
                            _unique_path(conflict_quarantine_root / relative),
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
                _move_local_path(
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
        _prune_empty_directories(quarantine_root)
        _prune_empty_directories(local_root / "_unsorted")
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
) -> list[_MoveResult]:
    """Remove historical quarantine copies after canonical bytes are present."""

    rows: list[_MoveResult] = []
    for candidate in candidates:
        if candidate.exists() and _same_file_contents(candidate, destination):
            rows.append(
                _remove_local_duplicate(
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


def _sorted_destination_relative_path(destination_key: str) -> Path | None:
    """Return a safe relative path below the canonical sorted S3 prefix."""

    relative = _relative_key_under_prefix(destination_key.strip("/"), CANONICAL_SORTED_PREFIX)
    if not relative:
        return None
    return _safe_relative_path(relative)


__all__ = ["reconcile_processed_unsorted_sources"]
