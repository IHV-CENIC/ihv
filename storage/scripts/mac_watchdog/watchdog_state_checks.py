"""Evaluate persisted upload, encrypted backup, and checksum-audit state.

The watchdog collector, its media-landing, Nextcloud push, and media folder checks, and the
Nextcloud audit use this owner for tolerant state reads and process liveness. Each check
retains its own missing-state and deadline policy.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import re
from typing import Any

from k8s.monitoring import monitor_checks
from common.io.json_helpers import load_json_object as _load_json_object_document
from common.values.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc
from storage.scripts.mac_watchdog import watchdog_contracts


def load_state(path: Path) -> dict[str, Any]:
    """Read one optional JSON state file, treating any failure as no state.

    Missing files, read failures, invalid JSON, and non-object JSON return empty state.
    Callers decide whether empty state means a baseline, a cache miss, or a failed check.

    Args:
        path: Watchdog observation, cache, or receipt file to read.

    Returns:
        Decoded state, or an empty object when reading or validation fails.
    """

    try:
        return _load_json_object_document(path)
    except (OSError, ValueError):
        return {}


def timestamp_age_seconds(value: Any, observed_at: datetime) -> float | None:
    """Return the age of one optional RFC 3339 timestamp from a state file.

    Args:
        value: Timestamp from the state file. ``None`` or an empty string means no event yet.
        observed_at: Observation time. A timestamp after it has age zero.

    Returns:
        Seconds from the timestamp to ``observed_at``, or ``None`` for an empty value.

    Raises:
        ValueError: If the value is not a timezone-qualified RFC 3339 timestamp.
    """

    if value in (None, ""):
        return None
    return max(0.0, (observed_at - _parse_aware_rfc3339_utc(str(value))).total_seconds())


def pid_is_alive(value: Any) -> bool:
    """Return whether a positive process identifier accepts a signal-zero probe.

    Args:
        value: State-file process identifier, converted to an integer before probing.

    Returns:
        False for nonpositive identifiers, conversions that raise ``TypeError`` or
        ``ValueError``, or probes that raise ``OSError``. True when the process accepts
        the probe. No signal is sent.

    Raises:
        OverflowError: If integer conversion or the OS probe cannot represent the identifier.
    """

    try:
        pid = int(value)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def nightly_upload_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report failed or over-deadline nightly-upload state from the internal disk.

    Args:
        config: State path and separate upload and pre-upload reconciliation deadlines.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with status, stage, age, deadline, and process liveness.
        Missing state passes. Completed uploads have no age limit. Running uploads
        require a live process and must meet the deadline. Invalid timestamps fail.
    """

    path = config.nightly_upload_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name="nightly-upload",
            ok=True,
            summary="nightly upload has not published stage state yet",
            details={"state_recorded": False},
        )
    payload = load_state(path)
    status = str(payload.get("status", ""))
    stage = str(payload.get("stage", ""))
    reason = str(payload.get("reason", ""))
    started_at = str(payload.get("stage_started_at", ""))
    try:
        started = _parse_aware_rfc3339_utc(started_at)
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name="nightly-upload",
            ok=False,
            summary=f"nightly upload state has an invalid stage timestamp: {exc}",
            details={"status": status, "stage": stage, "error_type": type(exc).__name__},
        )
    observed_at = now or datetime.now(timezone.utc)
    age_seconds = max(0.0, (observed_at - started).total_seconds())
    maximum_age = (
        config.nightly_upload_reconcile_max_age_seconds
        if stage == "pre-upload-reconcile"
        else config.nightly_upload_max_age_seconds
    )
    valid_status = status in {"running", "ok", "failing"}
    process_alive = status != "running" or pid_is_alive(payload.get("pid"))
    ok = (
        valid_status
        and status != "failing"
        and process_alive
        and (status == "ok" or age_seconds <= maximum_age)
    )
    if not valid_status:
        summary = f"nightly upload state has unsupported status {status!r}"
    elif status == "failing":
        summary = f"nightly upload failed during {stage}: {reason or 'no reason recorded'}"
    elif status == "running" and not process_alive:
        summary = (
            f"nightly upload state says {stage} is running but pid "
            f"{payload.get('pid', 'unknown')} is not active"
        )
    elif status == "running" and not ok:
        summary = (
            f"nightly upload stage {stage} has run {age_seconds:.1f}s "
            f"(limit {maximum_age:.0f}s)"
        )
    else:
        summary = (
            f"nightly upload status={status}, stage={stage}, age={age_seconds:.1f}s, "
            f"limit={maximum_age:.0f}s"
        )
    return monitor_checks.CheckResult(
        name="nightly-upload",
        ok=ok,
        summary=summary,
        details={
            "status": status,
            "stage": stage,
            "reason": reason,
            "stage_started_at": started_at,
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age,
            "process_alive": process_alive,
        },
    )


def archive_backup_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a failed or overdue encrypted archive backup.

    Args:
        config: Archive receipt path and maximum completion age.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with receipt details. Success requires a positive byte count,
        a lowercase SHA-256 digest, a dump archive name, and a fresh completion time.
        Missing, failed, invalid, or future-dated receipts fail. The check reads the
        receipt without reading or decrypting the archive itself.
    """

    path = config.archive_backup_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name="archive-backup",
            ok=False,
            summary="encrypted archive backup has not published state",
            details={"state_recorded": False},
        )
    payload = load_state(path)
    status = str(payload.get("status", ""))
    if status == "failing":
        exit_code = payload.get("exit_code")
        return monitor_checks.CheckResult(
            name="archive-backup",
            ok=False,
            summary=f"encrypted archive backup failed with exit code {exit_code}",
            details={
                "status": status,
                "exit_code": exit_code,
                "failed_at": payload.get("failed_at"),
            },
        )
    if status != "ok":
        return monitor_checks.CheckResult(
            name="archive-backup",
            ok=False,
            summary=f"encrypted archive backup has unsupported status {status!r}",
            details={"status": status},
        )
    completed_at = str(payload.get("completed_at", ""))
    try:
        completed = _parse_aware_rfc3339_utc(completed_at)
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name="archive-backup",
            ok=False,
            summary=f"encrypted archive backup has an invalid completion time: {exc}",
            details={"status": status, "completed_at": completed_at},
        )
    backup_file = payload.get("backup_file")
    backup_bytes = payload.get("bytes")
    sha256 = payload.get("sha256")
    valid_receipt = (
        isinstance(backup_file, str)
        and backup_file.endswith(".dump.age")
        and isinstance(backup_bytes, int)
        and not isinstance(backup_bytes, bool)
        and backup_bytes > 0
        and isinstance(sha256, str)
        and re.fullmatch(r"[0-9a-f]{64}", sha256) is not None
    )
    observed_at = now or datetime.now(timezone.utc)
    age_seconds = (observed_at - completed).total_seconds()
    future_dated = age_seconds < 0
    ok = (
        valid_receipt
        and not future_dated
        and age_seconds <= config.archive_backup_max_age_seconds
    )
    if not valid_receipt:
        summary = "encrypted archive backup state has an incomplete success receipt"
    elif future_dated:
        summary = "encrypted archive backup completion time is in the future"
    elif not ok:
        summary = (
            f"encrypted archive backup is {age_seconds:.1f}s old "
            f"(limit {config.archive_backup_max_age_seconds:.0f}s)"
        )
    else:
        summary = f"encrypted archive backup verified {age_seconds:.1f}s ago"
    return monitor_checks.CheckResult(
        name="archive-backup",
        ok=ok,
        summary=summary,
        details={
            "status": status,
            "completed_at": completed_at,
            "backup_file": backup_file,
            "bytes": backup_bytes,
            "sha256": sha256,
            "age_seconds": age_seconds,
            "maximum_age_seconds": config.archive_backup_max_age_seconds,
        },
    )


def companion_backup_check(
    config: watchdog_contracts.WatchdogConfig,
    name: str,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Check a core or service-state receipt from the same Mac backup directory.

    Args:
        config: Archive receipt directory and maximum completion age.
        name: ``core-backup`` selects one core dump. Other names select the three
            service-state receipts for Redis and both Mosquitto brokers.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with completion age and receipt completeness. Each receipt
        must have the expected timestamped filename, positive byte count, and digest.
        Missing, failed, incomplete, stale, or future-dated state fails.
    """

    path = config.archive_backup_state_file.with_name(f"chirpstack-{name}-state.json")
    if not path.exists():
        return monitor_checks.CheckResult(
            name=name,
            ok=False,
            summary=f"{name} has not published backup state",
            details={"state_recorded": False},
        )
    payload = load_state(path)
    status = payload.get("status")
    if status != "ok":
        return monitor_checks.CheckResult(
            name=name,
            ok=False,
            summary=f"{name} backup status is {status!r}",
            details={"status": status, "exit_code": payload.get("exit_code")},
        )
    try:
        completed = _parse_aware_rfc3339_utc(str(payload.get("completed_at", "")))
    except (TypeError, ValueError):
        completed = None
    age_seconds = (
        ((now or datetime.now(timezone.utc)) - completed).total_seconds()
        if completed is not None
        else None
    )
    files: object
    if name == "core-backup":
        file = payload.get("backup_file")
        files = {
            "core": {
                "backup_file": file,
                "bytes": payload.get("bytes"),
                "sha256": payload.get("sha256"),
            }
        }
        patterns = {"core": r"chirpstack-[0-9]{8}T[0-9]{6}Z\.dump\.age"}
    else:
        files = payload.get("backups")
        patterns = {
            "redis": r"redis-[0-9]{8}T[0-9]{6}Z\.rdb\.age",
            "mosquitto": r"mosquitto-[0-9]{8}T[0-9]{6}Z\.db\.age",
            "mosquitto_archive": r"mosquitto_archive-[0-9]{8}T[0-9]{6}Z\.db\.age",
        }
    receipt_ok = False
    if isinstance(files, dict) and set(files) == set(patterns):
        receipt_ok = True
        for component, pattern in patterns.items():
            entry = files[component]
            if not isinstance(entry, dict):
                receipt_ok = False
                break
            filename = entry.get("backup_file")
            size = entry.get("bytes")
            digest = entry.get("sha256")
            if not (
                isinstance(filename, str)
                and re.fullmatch(pattern, filename) is not None
                and isinstance(size, int)
                and not isinstance(size, bool)
                and size > 0
                and isinstance(digest, str)
                and re.fullmatch(r"[0-9a-f]{64}", digest) is not None
            ):
                receipt_ok = False
                break
    ok = (
        receipt_ok
        and age_seconds is not None
        and 0 <= age_seconds <= config.archive_backup_max_age_seconds
    )
    return monitor_checks.CheckResult(
        name=name,
        ok=ok,
        summary=(
            f"{name} backup verified {age_seconds:.1f}s ago"
            if ok and age_seconds is not None
            else f"{name} backup receipt is incomplete or stale"
        ),
        details={
            "status": status,
            "completed_at": payload.get("completed_at"),
            "age_seconds": age_seconds,
            "maximum_age_seconds": config.archive_backup_max_age_seconds,
            "receipt_complete": receipt_ok,
        },
    )


def checksum_audit_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report the independent weekly audit's failure, stall, or missing run.

    Args:
        config: Audit state path, run deadline, and maximum completed-run age.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with status, age, selected deadline, and process liveness.
        Running audits require a live process and use the run deadline. Completed
        audits use the freshness limit. Missing or invalid state and failed runs fail.
    """

    path = config.checksum_audit_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name="checksum-audit",
            ok=False,
            summary="checksum audit has not published state",
            details={"state_recorded": False},
        )
    payload = load_state(path)
    status = str(payload.get("status", ""))
    reason = str(payload.get("reason", ""))
    started_at = str(payload.get("run_started_at", ""))
    try:
        started = _parse_aware_rfc3339_utc(started_at)
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name="checksum-audit",
            ok=False,
            summary=f"checksum audit state has an invalid run timestamp: {exc}",
            details={"status": status, "error_type": type(exc).__name__},
        )
    observed_at = now or datetime.now(timezone.utc)
    age_seconds = max(0.0, (observed_at - started).total_seconds())
    maximum_age = (
        config.checksum_audit_run_max_age_seconds
        if status == "running"
        else config.checksum_audit_max_age_seconds
    )
    valid_status = status in {"running", "ok", "failing"}
    process_alive = status != "running" or pid_is_alive(payload.get("pid"))
    ok = valid_status and status != "failing" and process_alive and age_seconds <= maximum_age
    if not valid_status:
        summary = f"checksum audit state has unsupported status {status!r}"
    elif status == "failing":
        summary = f"checksum audit failed: {reason or 'no reason recorded'}"
    elif not process_alive:
        summary = "checksum audit state says running but its process is not active"
    elif age_seconds > maximum_age:
        summary = f"checksum audit {status} for {age_seconds:.1f}s (limit {maximum_age:.0f}s)"
    else:
        summary = f"checksum audit status={status}, age={age_seconds:.1f}s"
    return monitor_checks.CheckResult(
        name="checksum-audit",
        ok=ok,
        summary=summary,
        details={
            "status": status,
            "reason": reason,
            "run_started_at": started_at,
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age,
            "process_alive": process_alive,
        },
    )
