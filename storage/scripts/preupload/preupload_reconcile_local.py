"""Execute audited local filesystem changes for pre-upload reconciliation.

This owner moves local sources through the configured rclone runner and holds audited
duplicates. It never deletes a duplicate. Generic comparison, conflict-path, and pruning
mechanics belong to
:mod:`storage.scripts.preupload.local_files`; remote URI and subprocess policy belong to
:mod:`storage.scripts.preupload.preupload_reconcile_rclone`.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from storage.scripts.preupload.preupload_reconcile_rclone import (
    CommandRunner as _CommandRunner,
)


@dataclass(frozen=True)
class MoveResult:
    """Represent one local reconcile action written to the audit report.

    Attributes:
        action: Audit status such as ``moved``, ``duplicate_held``, ``hold_failed``,
            ``kept_in_quarantine``, ``dry_run``, or ``missing``.
        source: Local source path.
        destination: Local destination or quarantine path.
        reason: Operator-facing explanation for the action.
        hold_path: Holding path for a verified duplicate, or empty for other actions.
    """

    action: str
    source: str
    destination: str
    reason: str
    hold_path: str = ""

    def to_dict(self) -> dict[str, str]:
        """Serialize the action for a JSON audit report.

        Returns:
            Action, source, destination, reason, and hold-path fields.
        """

        return {
            "action": self.action,
            "source": self.source,
            "destination": self.destination,
            "reason": self.reason,
            "hold_path": self.hold_path,
        }


def move_local_path(
    source: Path,
    destination: Path,
    *,
    dry_run: bool,
    rclone_bin: str,
    runner: _CommandRunner,
    reason: str,
) -> MoveResult:
    """Move one local path with rclone or record why it could not move.

    Args:
        source: Local file or directory to move.
        destination: Target path for the move.
        dry_run: Whether rclone should plan the move without changing local files.
        rclone_bin: Executable used to run the rclone command.
        runner: Callable that executes one assembled command.
        reason: Operator-facing reason recorded with the move result.

    Returns:
        A move result containing ``missing``, ``dry_run``, or ``moved`` status.
    """

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    if not dry_run:
        destination.parent.mkdir(parents=True, exist_ok=True)
    command = [rclone_bin, "moveto", str(source), str(destination)]
    if dry_run:
        command.append("--dry-run")
    runner(command)
    return MoveResult("dry_run" if dry_run else "moved", str(source), str(destination), reason)


def hold_local_duplicate(
    source: Path,
    destination: Path,
    *,
    hold_path: Path,
    dry_run: bool,
    reason: str,
) -> MoveResult:
    """Move a verified local duplicate into its holding path.

    The move is one rename on the same volume, so the file keeps its modification time. An
    occupied holding path or a failed rename leaves the source in place. This function never
    deletes the duplicate.

    Args:
        source: Duplicate local file that matches its canonical destination.
        destination: Verified canonical file retained by the workflow.
        hold_path: Unused path that receives the duplicate.
        dry_run: Whether to report the hold without changing local files.
        reason: Operator-facing reason recorded with the result.

    Returns:
        A missing, dry-run duplicate, failed hold, or completed hold audit row.
    """

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    held = str(hold_path)
    if dry_run:
        return MoveResult("dry_run_duplicate", str(source), str(destination), reason, held)
    if os.path.lexists(hold_path):
        return MoveResult(
            "hold_failed",
            str(source),
            str(destination),
            f"{reason}; hold path already exists",
            held,
        )
    try:
        hold_path.parent.mkdir(parents=True, exist_ok=True)
        source.rename(hold_path)
    except OSError as exc:
        return MoveResult(
            "hold_failed", str(source), str(destination), f"{reason}; hold failed: {exc}", held
        )
    return MoveResult("duplicate_held", str(source), str(destination), reason, held)


__all__ = [
    "MoveResult",
    "hold_local_duplicate",
    "move_local_path",
]
