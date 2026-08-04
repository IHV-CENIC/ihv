"""Reconcile processed local ``_unsorted`` sources before the backup upload.

This module owns local candidate discovery, canonical-destination decisions, and quarantine
cleanup. The non-mutating :mod:`preupload_reconcile_unsorted_report` owner supplies validated
report plans, while :mod:`preupload_reconcile_runtime` supplies local move and path mechanics.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .preupload_reconcile_runtime import CommandRunner as _CommandRunner
from .preupload_reconcile_runtime import MoveResult as _MoveResult
from .preupload_reconcile_runtime import move_local_path as _move_local_path
from .preupload_reconcile_runtime import prune_empty_directories as _prune_empty_directories
from .preupload_reconcile_runtime import remove_local_duplicate as _remove_local_duplicate
from .preupload_reconcile_runtime import run_command as _run_command
from .preupload_reconcile_runtime import same_file_contents as _same_file_contents
from .preupload_reconcile_runtime import unique_path as _unique_path
from .preupload_reconcile_unsorted_report import (
    ProcessedUnsortedSourcePlan as _ProcessedUnsortedSourcePlan,
)
from .preupload_reconcile_unsorted_report import (
    load_processed_unsorted_plans as _load_processed_unsorted_plans,
)


@dataclass(frozen=True)
class _ReconcileSettings:
    """Local paths and move mechanics shared by processed-source executors.

    Attributes:
        local_root: Current raw-upload root.
        sorted_root: Canonical sorted-media root.
        quarantine_root: Root containing timestamped historical quarantines.
        conflict_quarantine_root: Current run's destination for unsafe or differing sources.
        dry_run: Whether moves and duplicate removals leave files unchanged.
        rclone_bin: Executable used for local moves.
        runner: Command runner used to execute rclone.
    """

    local_root: Path
    sorted_root: Path
    quarantine_root: Path
    conflict_quarantine_root: Path
    dry_run: bool
    rclone_bin: str
    runner: _CommandRunner


class _ProcessedSourceReconciler:
    """Execute every planned destination for one processed unsorted source.

    The executor consumes current and historical candidates in report order, suppresses
    duplicate destinations, and records whether an earlier operation already handled the
    source so later absent candidates remain idempotent.
    """

    def __init__(
        self,
        plan: _ProcessedUnsortedSourcePlan,
        settings: _ReconcileSettings,
    ) -> None:
        """Prepare ordered local candidates and empty execution state.

        Args:
            plan: Validated destinations for one source.
            settings: Shared local roots and move mechanics.
        """

        self._plan = plan
        self._settings = settings
        self._candidates = _local_reconcile_candidates(
            settings.local_root,
            settings.quarantine_root,
            plan.source_relative,
        )
        self._handled_source = False
        self._seen_destinations: set[Path] = set()
        self._rows: list[_MoveResult] = []

    def reconcile(self) -> list[_MoveResult]:
        """Execute the source plan and return its ordered audit rows."""

        for destination_relative in self._plan.destination_relatives:
            if destination_relative is None:
                self._quarantine_unsafe_destination()
                continue
            destination = self._settings.sorted_root / destination_relative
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
                    str(self._settings.local_root / self._plan.source_relative),
                    "",
                    "processed source has no safe sorted destination",
                )
            )
            return
        self._rows.append(
            self._move(
                candidate,
                _unique_path(
                    self._settings.conflict_quarantine_root / self._plan.source_relative
                ),
                reason=(
                    "processed source quarantined because the copy report has no safe "
                    "sorted destination"
                ),
            )
        )
        self._handled_source = True

    def _reconcile_destination(self, destination: Path) -> None:
        """Move, deduplicate, quarantine, or classify one planned destination."""

        candidate = self._next_candidate()
        if candidate is None:
            self._record_absent_source(destination)
        elif destination.exists():
            self._reconcile_existing_destination(candidate, destination)
        else:
            self._move_to_canonical_destination(candidate, destination)

    def _record_absent_source(self, destination: Path) -> None:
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
                str(self._settings.local_root / self._plan.source_relative),
                str(destination),
                reason,
            )
        )

    def _reconcile_existing_destination(self, candidate: Path, destination: Path) -> None:
        """Remove a matching source or quarantine one that differs from canonical bytes."""

        if _same_file_contents(candidate, destination):
            self._rows.append(
                _remove_local_duplicate(
                    candidate,
                    destination,
                    dry_run=self._settings.dry_run,
                    reason=(
                        "processed source is byte-identical to its canonical local destination"
                    ),
                )
            )
            self._drain_identical_candidates(destination)
        else:
            self._rows.append(
                self._move(
                    candidate,
                    _unique_path(
                        self._settings.conflict_quarantine_root / self._plan.source_relative
                    ),
                    reason=(
                        "processed source quarantined because the canonical local destination "
                        "differs"
                    ),
                )
            )
        self._handled_source = True

    def _move_to_canonical_destination(self, candidate: Path, destination: Path) -> None:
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

    def _drain_identical_candidates(self, destination: Path) -> None:
        """Remove remaining matching candidates after a non-dry-run canonical result."""

        if self._settings.dry_run:
            return
        self._rows.extend(
            _remove_identical_quarantine_duplicates(self._candidates, destination)
        )
        self._candidates = [path for path in self._candidates if path.exists()]

    def _next_candidate(self) -> Path | None:
        """Pop the next current or historical source candidate when one remains."""

        return self._candidates.pop(0) if self._candidates else None

    def _move(self, source: Path, destination: Path, *, reason: str) -> _MoveResult:
        """Move one candidate with the shared execution settings."""

        return _move_local_path(
            source,
            destination,
            dry_run=self._settings.dry_run,
            rclone_bin=self._settings.rclone_bin,
            runner=self._settings.runner,
            reason=reason,
        )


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

    settings = _ReconcileSettings(
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=quarantine_root,
        conflict_quarantine_root=conflict_quarantine_root,
        dry_run=dry_run,
        rclone_bin=rclone_bin,
        runner=runner or _run_command,
    )
    rows: list[_MoveResult] = []
    for plan in _load_processed_unsorted_plans(copy_report, s3_prefix=s3_prefix):
        rows.extend(_ProcessedSourceReconciler(plan, settings).reconcile())
    if not dry_run:
        _prune_empty_directories(quarantine_root)
        _prune_empty_directories(local_root / "_unsorted")
    return rows


def _local_reconcile_candidates(
    local_root: Path,
    quarantine_root: Path,
    source_relative: Path,
) -> list[Path]:
    """Return current and historical local copies for one processed source.

    Args:
        local_root: Current raw-upload root.
        quarantine_root: Root containing timestamped historical quarantines.
        source_relative: Validated source path below both roots.

    Returns:
        Existing file candidates in current-source then timestamped-quarantine order.
    """

    candidates: list[Path] = []
    source = local_root / source_relative
    if source.exists():
        candidates.append(source)
    if quarantine_root.is_dir():
        pattern = f"*/{source_relative.as_posix()}"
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


__all__ = ["reconcile_processed_unsorted_sources"]
