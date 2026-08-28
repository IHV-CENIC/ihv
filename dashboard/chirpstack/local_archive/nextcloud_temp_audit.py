"""Audit aged Nextcloud transfer chunks outside media sorting reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Mapping

from scripts.nextcloud_temp_files import nextcloud_temporary_file_parts


@dataclass(frozen=True)
class NextcloudTempAudit:
    """Represent one bounded local audit of Nextcloud temporary transfer files."""

    checked_at: str
    root: str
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

        return {"version": 2, **asdict(self)}


def audit_nextcloud_temp_files(
    root: Path,
    *,
    now: datetime | None = None,
    orphan_age_seconds: float = 86_400,
    confirmation_seconds: float = 21_600,
    previous_payload: Mapping[str, Any] | None = None,
    sample_limit: int = 20,
) -> NextcloudTempAudit:
    """Scan one unsorted store and confirm unchanged aged chunks as orphaned.

    Args:
        root: Local unsorted-media tree owned by the Nextcloud-backed backup volume.
        now: Optional timezone-aware observation time for deterministic tests.
        orphan_age_seconds: Minimum file age before a chunk is considered orphaned.
        confirmation_seconds: Minimum unchanged observation period after the age threshold.
        previous_payload: Prior audit payload used only to prove size and mtime stability.
        sample_limit: Maximum orphan records retained in the credential-free state report.

    Returns:
        Aggregate and sampled orphan evidence suitable for watchdog state and alerts.

    Raises:
        FileNotFoundError: If the expected unsorted root is unavailable.
        ValueError: If the age threshold or sample bound is invalid.
    """

    if orphan_age_seconds < 0 or confirmation_seconds <= 0:
        raise ValueError("audit age must be nonnegative and confirmation must be positive")
    if sample_limit < 1:
        raise ValueError("sample_limit must be positive")
    if not root.is_dir():
        raise FileNotFoundError(f"Nextcloud unsorted root is unavailable: {root}")

    observed_at = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise ValueError("now must include a timezone")
    observed_epoch = observed_at.timestamp()
    temporary_count = active_count = orphan_bytes = 0
    candidate_records: list[dict[str, Any]] = []
    candidate_groups: set[tuple[str, str]] = set()
    orphan_records: list[dict[str, Any]] = []
    orphan_groups: dict[tuple[str, str], bool] = {}
    previous_by_path = _previous_observations(previous_payload)

    for directory, _, file_names in os.walk(root):
        parent = Path(directory)
        for file_name in file_names:
            identity = nextcloud_temporary_file_parts(file_name)
            if identity is None:
                continue
            temporary_count += 1
            path = parent / file_name
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            age_seconds = max(0.0, observed_epoch - stat.st_mtime)
            if age_seconds < orphan_age_seconds:
                active_count += 1
                continue
            relative_path = path.relative_to(root).as_posix()
            original_path = path.with_name(str(identity["original_name"]))
            counterpart_exists = original_path.is_file()
            group_path = original_path.relative_to(root).as_posix()
            transfer_group = (group_path, str(identity["transfer_id"]))
            candidate_groups.add(transfer_group)
            previous = previous_by_path.get(relative_path) or {}
            stable_since = observed_at
            if (
                int(previous.get("size") or -1) == stat.st_size
                and int(previous.get("modified_at_ns") or -1) == stat.st_mtime_ns
            ):
                stable_since = _valid_stable_since(
                    previous.get("stable_since"),
                    observed_at,
                )
            stable_seconds = max(0.0, (observed_at - stable_since).total_seconds())
            record = {
                "relative_path": relative_path,
                "original_relative_path": group_path,
                "size": stat.st_size,
                "modified_at_ns": stat.st_mtime_ns,
                "age_seconds": round(age_seconds, 3),
                "stable_since": stable_since.astimezone(timezone.utc).isoformat(),
                "stable_seconds": round(stable_seconds, 3),
                "transfer_id": identity["transfer_id"],
                "chunk_count": identity["chunk_count"],
                "chunk_index": identity["chunk_index"],
                "complete_counterpart_present": counterpart_exists,
            }
            candidate_records.append(record)
            if stable_seconds < confirmation_seconds:
                continue
            orphan_groups[transfer_group] = counterpart_exists
            orphan_bytes += stat.st_size
            orphan_records.append(record)

    candidate_records.sort(key=lambda item: item["relative_path"])
    orphan_records.sort(key=lambda item: (-float(item["age_seconds"]), item["relative_path"]))
    complete_groups = sum(orphan_groups.values())
    return NextcloudTempAudit(
        checked_at=observed_at.astimezone(timezone.utc).isoformat(),
        root=str(root),
        orphan_age_seconds=orphan_age_seconds,
        confirmation_seconds=confirmation_seconds,
        temporary_file_count=temporary_count,
        aged_candidate_file_count=len(candidate_records),
        aged_candidate_group_count=len(candidate_groups),
        unconfirmed_aged_file_count=len(candidate_records) - len(orphan_records),
        orphan_file_count=len(orphan_records),
        orphan_group_count=len(orphan_groups),
        active_file_count=active_count,
        orphan_bytes=orphan_bytes,
        complete_counterpart_group_count=complete_groups,
        missing_counterpart_group_count=len(orphan_groups) - complete_groups,
        candidate_observations=tuple(candidate_records),
        orphan_samples=tuple(orphan_records[:sample_limit]),
    )


def _previous_observations(
    payload: Mapping[str, Any] | None,
) -> dict[str, Mapping[str, Any]]:
    values = (payload or {}).get("candidate_observations") or ()
    if not isinstance(values, (list, tuple)):
        return {}
    return {
        str(item["relative_path"]): item
        for item in values
        if isinstance(item, Mapping) and item.get("relative_path")
    }


def _valid_stable_since(value: Any, observed_at: datetime) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return observed_at
    if parsed.tzinfo is None or parsed > observed_at:
        return observed_at
    return parsed.astimezone(timezone.utc)


__all__ = ["NextcloudTempAudit", "audit_nextcloud_temp_files"]
