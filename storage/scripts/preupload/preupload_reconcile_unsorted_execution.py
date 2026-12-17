"""Execute typed processed-unsorted plans against local backup storage.

The backup coordinator supplies validated report plans and one immutable execution context.
This direct mutation owner resolves each destination, delegates candidate inventory, holds
verified duplicates, quarantines conflicts, and prunes emptied source directories. A verified
duplicate moves into the run's holding folder at its path below its tree root. Nothing here
deletes a file.
"""

from __future__ import annotations

from collections.abc import Sequence as _Sequence
from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path

from storage.scripts.preupload import preupload_reconcile_unsorted_candidates as _candidates
from storage.scripts.preupload.local_files import (
    prune_empty_directories as _prune_empty_directories,
)
from storage.scripts.preupload.local_files import same_file_contents as _same_file_contents
from storage.scripts.preupload.local_files import unique_path as _unique_path
from storage.scripts.preupload.preupload_reconcile_local import MoveResult as _MoveResult
from storage.scripts.preupload.preupload_reconcile_local import (
    move_local_path as _move_local_path,
)
from storage.scripts.preupload.preupload_reconcile_local import (
    hold_local_duplicate as _hold_local_duplicate,
)
from storage.scripts.preupload.preupload_reconcile_rclone import (
    CommandRunner as _CommandRunner,
)
from storage.scripts.preupload.preupload_reconcile_rclone import run_command as _run_command
from storage.scripts.preupload.preupload_reconcile_unsorted_report import (
    ProcessedUnsortedSourcePlan as _ProcessedUnsortedSourcePlan,
)


@_dataclass(frozen=True)
class ProcessedUnsortedExecutionContext:
    """Hold local roots and move mechanics for processed-source execution.

    Attributes:
        local_root: Current raw-upload root.
        sorted_root: Canonical sorted-media root.
        quarantine_root: Root containing timestamped historical quarantines.
        conflict_quarantine_root: Current run's destination for unsafe or differing sources.
        hold_root: Current run's holding folder for verified duplicates.
        dry_run: Whether moves and duplicate holds leave files unchanged.
        rclone_bin: Executable used for local moves.
        runner: Command runner used to execute rclone.
    """

    local_root: _Path
    sorted_root: _Path
    quarantine_root: _Path
    conflict_quarantine_root: _Path
    hold_root: _Path
    dry_run: bool
    rclone_bin: str
    runner: _CommandRunner = _run_command


class _ProcessedSourceReconciler:
    """Execute every planned destination for one processed unsorted source.

    The executor consumes current and historical candidates in report order, suppresses
    duplicate destinations, and records whether an earlier operation already handled the
    source so later absent candidates remain idempotent.
    """

    def __init__(
        self,
        plan: _ProcessedUnsortedSourcePlan,
        execution: ProcessedUnsortedExecutionContext,
    ) -> None:
        """Prepare ordered local candidates and empty execution state.

        Args:
            plan: Validated destinations for one source.
            execution: Shared local roots and move mechanics.
        """

        self._plan = plan
        self._execution = execution
        self._candidates = _candidates.local_reconcile_candidates(
            execution.local_root,
            execution.quarantine_root,
            plan.source_relative,
        )
        self._handled_source = False
        self._seen_destinations: set[_Path] = set()
        self._rows: list[_MoveResult] = []

    def reconcile(self) -> list[_MoveResult]:
        """Execute the source plan and return its ordered audit rows."""

        for destination_relative in self._plan.destination_relatives:
            if destination_relative is None:
                self._quarantine_unsafe_destination()
                continue
            root = (
                self._execution.local_root
                if self._plan.destination_root == "upload"
                else self._execution.sorted_root
            )
            if self._plan.destination_root == "archive":
                root = root.parent if root.name == "BLOCKS" else root
            destination = root / destination_relative
            if destination in self._seen_destinations:
                continue
            self._seen_destinations.add(destination)
            self._reconcile_destination(destination)
        return self._rows

    def _quarantine_unsafe_destination(self) -> None:
        """Quarantine one available candidate for an unsafe report destination."""

        candidate = self._next_candidate()
        if candidate is None:
            self._rows.append(
                _MoveResult(
                    "already_reconciled" if self._handled_source else "missing",
                    str(self._execution.local_root / self._plan.source_relative),
                    "",
                    "processed source has no safe sorted destination",
                )
            )
            return
        self._rows.append(
            self._quarantine(
                candidate,
                "",
                reason="the copy report has no safe sorted destination",
            )
        )
        self._handled_source = True

    def _reconcile_destination(self, destination: _Path) -> None:
        """Move, deduplicate, quarantine, or classify one planned destination."""

        candidate = self._next_candidate()
        if candidate is None:
            self._record_absent_source(destination)
        elif destination.exists():
            self._reconcile_existing_destination(candidate, destination)
        else:
            self._move_to_canonical_destination(candidate, destination)

    def _record_absent_source(self, destination: _Path) -> None:
        """Record a plan whose current and historical source copies are absent."""

        if destination.exists():
            action = "already_reconciled"
            reason = (
                "canonical local destination already exists and the processed source is absent"
            )
        else:
            action = "already_reconciled" if self._handled_source else "missing"
            reason = "processed source already reconciled or not present locally"
        self._rows.append(
            _MoveResult(
                action,
                str(self._execution.local_root / self._plan.source_relative),
                str(destination),
                reason,
            )
        )

    def _reconcile_existing_destination(self, candidate: _Path, destination: _Path) -> None:
        """Hold a matching source or quarantine one that differs from canonical bytes."""

        if _same_file_contents(candidate, destination):
            self._rows.append(
                _hold_local_duplicate(
                    candidate,
                    destination,
                    hold_path=self._hold_path(candidate),
                    dry_run=self._execution.dry_run,
                    reason=(
                        "processed source is byte-identical to its canonical local destination"
                    ),
                )
            )
            self._drain_identical_candidates(destination)
        else:
            self._rows.append(
                self._quarantine(
                    candidate,
                    str(destination),
                    reason="the canonical local destination differs",
                )
            )
        self._handled_source = True

    def _move_to_canonical_destination(self, candidate: _Path, destination: _Path) -> None:
        """Move a candidate into canonical storage and drain matching historical copies."""

        self._rows.append(
            self._move(
                candidate,
                destination,
                reason="processed source moved to its reported canonical local destination",
            )
        )
        self._handled_source = True
        if destination.exists():
            self._drain_identical_candidates(destination)

    def _drain_identical_candidates(self, destination: _Path) -> None:
        """Hold remaining matching candidates after a non-dry-run canonical result."""

        if self._execution.dry_run:
            return
        self._rows.extend(
            _candidates.hold_identical_quarantine_duplicates(
                self._candidates,
                destination,
                self._hold_path,
            )
        )
        self._candidates = [path for path in self._candidates if path.exists()]

    def _hold_path(self, candidate: _Path) -> _Path:
        """Map one candidate to its path below the run's holding folder.

        A current source keeps its path below the upload root. A historical copy keeps its
        path below the quarantine root, under that root's folder name.
        """

        hold_root = self._execution.hold_root
        if candidate.is_relative_to(self._execution.local_root):
            return hold_root / candidate.relative_to(self._execution.local_root)
        quarantine_root = self._execution.quarantine_root
        return hold_root / quarantine_root.name / candidate.relative_to(quarantine_root)

    def _next_candidate(self) -> _Path | None:
        """Pop the next current or historical source candidate when one remains."""

        return self._candidates.pop(0) if self._candidates else None

    def _quarantine(self, candidate: _Path, conflict: str, *, reason: str) -> _MoveResult:
        """Quarantine a current source, or keep a historical copy where it already is.

        A copy below the quarantine root is already quarantined. Moving it again would put
        the same file into each new run's folder.

        Args:
            candidate: Current or historical source copy.
            conflict: Canonical destination that differs, or empty when none is safe.
            reason: Why the source cannot go to canonical storage.

        Returns:
            A ``kept_in_quarantine`` row for a historical copy, else the move row.
        """

        if candidate.is_relative_to(self._execution.quarantine_root):
            return _MoveResult(
                "kept_in_quarantine",
                str(candidate),
                conflict,
                f"historical quarantine copy kept in place because {reason}",
            )
        return self._move(
            candidate,
            _unique_path(
                self._execution.conflict_quarantine_root / self._plan.source_relative
            ),
            reason=f"processed source quarantined because {reason}",
        )

    def _move(self, source: _Path, destination: _Path, *, reason: str) -> _MoveResult:
        """Move one candidate with the shared execution context."""

        return _move_local_path(
            source,
            destination,
            dry_run=self._execution.dry_run,
            rclone_bin=self._execution.rclone_bin,
            runner=self._execution.runner,
            reason=reason,
        )


def execute_processed_unsorted_plans(
    plans: _Sequence[_ProcessedUnsortedSourcePlan],
    execution: ProcessedUnsortedExecutionContext,
) -> list[_MoveResult]:
    """Execute validated processed-source plans and prune emptied source directories.

    Args:
        plans: Validated source and destination plans in report order.
        execution: Local roots, dry-run mode, and move mechanics for this run.

    Returns:
        One audit result per local move, duplicate cleanup, conflict, or missing source.
    """

    rows: list[_MoveResult] = []
    for plan in plans:
        rows.extend(_ProcessedSourceReconciler(plan, execution).reconcile())
    if not execution.dry_run:
        _prune_empty_directories(execution.quarantine_root)
        _prune_empty_directories(execution.local_root / "_unsorted")
    return rows


__all__ = ["ProcessedUnsortedExecutionContext", "execute_processed_unsorted_plans"]
