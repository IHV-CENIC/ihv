"""Audit aged Nextcloud transfer chunks in the Mac Studio media trees."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import heapq
import os
from pathlib import Path
from typing import Any, Mapping

from storage.scripts.nextcloud_temp_files import nextcloud_temporary_file_parts
from common.values.time_helpers import parse_aware_rfc3339_utc


# Receives each listed folder: the tree root, the folder path, and its file names.
FolderVisitor = Callable[[Path, str, Sequence[str]], None]


@dataclass(frozen=True)
class NextcloudTempAudit:
    """Represent one bounded local audit of Nextcloud temporary transfer files."""

    checked_at: str
    roots: tuple[str, ...]
    orphan_age_seconds: float
    confirmation_seconds: float
    temporary_file_count: int
    aged_candidate_file_count: int
    aged_candidate_group_count: int
    unconfirmed_aged_file_count: int
    orphan_file_count: int
    orphan_group_count: int
    active_file_count: int
    orphan_bytes: int
    complete_counterpart_group_count: int
    missing_counterpart_group_count: int
    candidate_observations: tuple[dict[str, Any], ...]
    orphan_samples: tuple[dict[str, Any], ...]

    def to_payload(self) -> dict[str, Any]:
        """Return a JSON-serializable audit payload."""

        return {"version": 3, **asdict(self)}


def audit_nextcloud_temp_files(
    roots: Sequence[Path],
    *,
    now: datetime | None = None,
    orphan_age_seconds: float = 86_400,
    confirmation_seconds: float = 21_600,
    previous_payload: Mapping[str, Any] | None = None,
    sample_limit: int = 20,
    visit: FolderVisitor | None = None,
) -> NextcloudTempAudit:
    """Scan the media trees and confirm unchanged aged chunks as orphaned.

    Args:
        roots: Local media trees that Nextcloud syncs, scanned in order.
        now: Optional timezone-aware observation time for deterministic tests.
        orphan_age_seconds: Minimum file age before a chunk is considered orphaned.
        confirmation_seconds: Minimum unchanged observation period after the age threshold.
        previous_payload: Prior audit payload used only to prove size and mtime stability.
            A version 2 payload from the one-root audit still matches by absolute path.
        sample_limit: Maximum orphan records retained in the credential-free state report.
        visit: Optional callback for each listed folder, so another audit can share this
            walk instead of reading the trees again.

    Returns:
        Aggregate and sampled orphan evidence suitable for watchdog state and alerts.
        Byte totals include all confirmed orphan records. Only the bounded sample is
        ordered by descending age, then root, then relative path.

    Raises:
        FileNotFoundError: If a media tree is unavailable.
        ValueError: If the age threshold or sample bound is invalid.
    """

    if orphan_age_seconds < 0 or confirmation_seconds <= 0:
        raise ValueError("audit age must be nonnegative and confirmation must be positive")
    if sample_limit < 1:
        raise ValueError("sample_limit must be positive")
    for root in roots:
        if not root.is_dir():
            raise FileNotFoundError(f"Nextcloud media tree is unavailable: {root}")

    observed_at = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise ValueError("now must include a timezone")

    scan = _scan_temporary_files(
        roots,
        observed_at=observed_at,
        orphan_age_seconds=orphan_age_seconds,
        confirmation_seconds=confirmation_seconds,
        previous_by_path=_previous_observations(previous_payload),
        visit=visit,
    )
    scan.candidate_records.sort(key=lambda item: (item["root"], item["relative_path"]))
    complete_groups = sum(scan.orphan_groups.values())
    return NextcloudTempAudit(
        checked_at=observed_at.astimezone(timezone.utc).isoformat(),
        roots=tuple(str(root) for root in roots),
        orphan_age_seconds=orphan_age_seconds,
        confirmation_seconds=confirmation_seconds,
        temporary_file_count=scan.temporary_count,
        aged_candidate_file_count=len(scan.candidate_records),
        aged_candidate_group_count=len(scan.candidate_groups),
        unconfirmed_aged_file_count=len(scan.candidate_records) - len(scan.orphan_records),
        orphan_file_count=len(scan.orphan_records),
        orphan_group_count=len(scan.orphan_groups),
        active_file_count=scan.active_count,
        orphan_bytes=sum(record["size"] for record in scan.orphan_records),
        complete_counterpart_group_count=complete_groups,
        missing_counterpart_group_count=len(scan.orphan_groups) - complete_groups,
        candidate_observations=tuple(scan.candidate_records),
        orphan_samples=tuple(
            heapq.nsmallest(
                sample_limit,
                scan.orphan_records,
                key=lambda item: (
                    -float(item["age_seconds"]),
                    item["root"],
                    item["relative_path"],
                ),
            )
        ),
    )


@dataclass
class _TempFileScan:
    """Accumulate one walk over the media trees.

    Attributes:
        temporary_count: Every Nextcloud temporary chunk seen.
        active_count: Chunks younger than the age threshold, which a transfer may
            still be writing.
        candidate_records: Aged chunk records, one per file.
        candidate_groups: Transfer groups holding at least one aged chunk.
        orphan_records: Aged chunk records that also stayed unchanged long enough.
        orphan_groups: Confirmed transfer groups, keyed by root, intended file, and
            transfer, mapped to whether the completed file is present beside the chunk.
    """

    temporary_count: int = 0
    active_count: int = 0
    candidate_records: list[dict[str, Any]] = field(default_factory=list)
    candidate_groups: set[tuple[str, str, str]] = field(default_factory=set)
    orphan_records: list[dict[str, Any]] = field(default_factory=list)
    orphan_groups: dict[tuple[str, str, str], bool] = field(default_factory=dict)


def _scan_temporary_files(
    roots: Sequence[Path],
    *,
    observed_at: datetime,
    orphan_age_seconds: float,
    confirmation_seconds: float,
    previous_by_path: Mapping[str, Mapping[str, Any]],
    visit: FolderVisitor | None,
) -> _TempFileScan:
    """Walk each tree once and sort every temporary chunk into the audit tallies.

    A chunk becomes an orphan in two stages. It must first be older than the age
    threshold, and it must then stay the same size and modification time for the
    confirmation period. The two stages keep a slow but live transfer out of the
    orphan report.

    Args:
        roots: Local media trees.
        observed_at: Timezone-aware observation time.
        orphan_age_seconds: Minimum file age before a chunk becomes a candidate.
        confirmation_seconds: Minimum unchanged period after the age threshold.
        previous_by_path: Prior observations keyed by absolute path.
        visit: Optional callback for each listed folder.

    Returns:
        The accumulated counts, records, and transfer groups.
    """

    scan = _TempFileScan()
    observed_epoch = observed_at.timestamp()
    for root in roots:
        for path, identity in _temporary_files(root, visit):
            scan.temporary_count += 1
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            age_seconds = max(0.0, observed_epoch - stat.st_mtime)
            if age_seconds < orphan_age_seconds:
                scan.active_count += 1
                continue
            record = _candidate_record(
                path,
                root=root,
                identity=identity,
                stat=stat,
                age_seconds=age_seconds,
                observed_at=observed_at,
                previous_by_path=previous_by_path,
            )
            transfer_group = (
                str(root),
                str(record["original_relative_path"]),
                str(record["transfer_id"]),
            )
            scan.candidate_groups.add(transfer_group)
            scan.candidate_records.append(record)
            if float(record["stable_seconds"]) < confirmation_seconds:
                continue
            scan.orphan_groups[transfer_group] = bool(record["complete_counterpart_present"])
            scan.orphan_records.append(record)
    return scan


def _temporary_files(
    root: Path, visit: FolderVisitor | None = None
) -> Iterator[tuple[Path, Mapping[str, Any]]]:
    """Yield each Nextcloud temporary chunk beneath the root with its parsed identity.

    Args:
        root: Local media tree.
        visit: Optional callback that receives each listed folder before its chunks.

    Yields:
        Each temporary chunk path with the transfer identity parsed from its name.
        A file whose name is not a temporary chunk is skipped.

    Raises:
        OSError: If a folder cannot be listed. A folder that disappears during the walk
            is skipped, because a concurrent move removed it.
    """

    # os.walk drops listing errors by default, so a folder that launchd cannot read would
    # count as empty and the audit would pass without seeing its chunks.
    for directory, _, file_names in os.walk(root, onerror=_raise_unless_vanished):
        if visit is not None:
            visit(root, directory, file_names)
        parent = Path(directory)
        for file_name in file_names:
            identity = nextcloud_temporary_file_parts(file_name)
            if identity is not None:
                yield parent / file_name, identity


def _raise_unless_vanished(error: OSError) -> None:
    """Stop the walk on a listing error, except for a folder that no longer exists.

    Args:
        error: Listing error that ``os.walk`` reports for one folder.

    Raises:
        OSError: The listing error, unless it reports a missing folder.
    """

    if not isinstance(error, FileNotFoundError):
        raise error


def _candidate_record(
    path: Path,
    *,
    root: Path,
    identity: Mapping[str, Any],
    stat: os.stat_result,
    age_seconds: float,
    observed_at: datetime,
    previous_by_path: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Describe one aged chunk, carrying forward how long it has been unchanged.

    The stability clock restarts whenever the size or modification time differs from
    the previous audit, so a chunk a transfer is still appending to never confirms.

    Args:
        path: Temporary chunk path.
        root: Local media tree, recorded and used for root-relative paths.
        identity: Transfer identity parsed from the chunk name.
        stat: Stat result already read for the chunk.
        age_seconds: Chunk age at the observation time.
        observed_at: Timezone-aware observation time.
        previous_by_path: Prior observations keyed by absolute path.

    Returns:
        The credential-free chunk record used for both candidates and orphans.
    """

    relative_path = path.relative_to(root).as_posix()
    original_path = path.with_name(str(identity["original_name"]))
    previous = previous_by_path.get(str(path)) or {}
    stable_since = observed_at
    if (
        int(previous.get("size") or -1) == stat.st_size
        and int(previous.get("modified_at_ns") or -1) == stat.st_mtime_ns
    ):
        stable_since = _valid_stable_since(previous.get("stable_since"), observed_at)
    return {
        "root": str(root),
        "relative_path": relative_path,
        "original_relative_path": original_path.relative_to(root).as_posix(),
        "size": stat.st_size,
        "modified_at_ns": stat.st_mtime_ns,
        "age_seconds": round(age_seconds, 3),
        "stable_since": stable_since.astimezone(timezone.utc).isoformat(),
        "stable_seconds": round(max(0.0, (observed_at - stable_since).total_seconds()), 3),
        "transfer_id": identity["transfer_id"],
        "chunk_count": identity["chunk_count"],
        "chunk_index": identity["chunk_index"],
        "complete_counterpart_present": original_path.is_file(),
    }


def _previous_observations(
    payload: Mapping[str, Any] | None,
) -> dict[str, Mapping[str, Any]]:
    """Index the previous audit's chunk observations by their absolute path.

    A version 2 payload names one root for all records, and a version 3 record names its
    own. Both resolve to the same absolute path for the same file. A missing or malformed
    prior payload reports as no observations, so every chunk restarts its stability clock.

    Args:
        payload: Previous audit payload, or None on the first run.

    Returns:
        The previous observation for each path that carried one.
    """

    values = (payload or {}).get("candidate_observations") or ()
    if not isinstance(values, (list, tuple)):
        return {}
    shared_root = str((payload or {}).get("root") or "")
    return {
        str(Path(str(item.get("root") or shared_root)) / str(item["relative_path"])): item
        for item in values
        if isinstance(item, Mapping)
        and item.get("relative_path")
        and (item.get("root") or shared_root)
    }


def _valid_stable_since(value: Any, observed_at: datetime) -> datetime:
    """Carry a previous stability start forward, rejecting an unusable one.

    An unparsable value and a value in the future both restart the clock at the
    observation time, so a bad prior report can never confirm an orphan early.

    Args:
        value: Stability start recorded by the previous audit.
        observed_at: This run's observation time.

    Returns:
        The stability start to use for this run.
    """

    try:
        parsed = parse_aware_rfc3339_utc(str(value))
    except (TypeError, ValueError):
        return observed_at
    if parsed > observed_at:
        return observed_at
    return parsed


__all__ = ["FolderVisitor", "NextcloudTempAudit", "audit_nextcloud_temp_files"]
