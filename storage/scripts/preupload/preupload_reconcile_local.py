"""Execute audited local filesystem changes for pre-upload reconciliation.

This owner moves local sources through the configured rclone runner and records audited
duplicate removals. Generic comparison, conflict-path, and pruning mechanics belong to
:mod:`storage.scripts.preupload.local_files`; remote URI and subprocess policy belong to
:mod:`storage.scripts.preupload.preupload_reconcile_rclone`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .preupload_reconcile_rclone import CommandRunner as _CommandRunner


@dataclass(frozen=True)
class MoveResult:
    """Represent one local reconcile action written to the audit report.

    Attributes:
        action: Audit status such as ``moved``, ``duplicate_removed``, ``dry_run``, or
            ``missing``.
        source: Local source path.
        destination: Local destination or quarantine path.
        reason: Operator-facing explanation for the action.
    """

    action: str
    source: str
    destination: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        """Serialize the action for a JSON audit report.

        Returns:
            Action, source, destination, and reason fields.
        """

        return {
            "action": self.action,
            "source": self.source,
            "destination": self.destination,
            "reason": self.reason,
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


def remove_local_duplicate(
    source: Path,
    destination: Path,
    *,
    dry_run: bool,
    reason: str,
) -> MoveResult:
    """Remove a local duplicate after its canonical destination is verified.

    Args:
        source: Duplicate local file eligible for removal.
        destination: Verified canonical file retained by the workflow.
        dry_run: Whether to report the removal without changing the source.
        reason: Operator-facing reason recorded with the result.

    Returns:
        A missing, dry-run duplicate, or completed duplicate-removal audit row.
    """

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    if dry_run:
        return MoveResult("dry_run_duplicate", str(source), str(destination), reason)
    source.unlink()
    return MoveResult("duplicate_removed", str(source), str(destination), reason)


__all__ = [
    "MoveResult",
    "move_local_path",
    "remove_local_duplicate",
]
