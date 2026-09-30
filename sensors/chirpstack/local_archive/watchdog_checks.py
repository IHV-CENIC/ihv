"""Collect Mac Studio archive host and state checks without alert or CLI policy."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Mapping

from sensors.chirpstack.local_archive import watchdog_compose_checks
from sensors.chirpstack.local_archive import watchdog_contracts
from sensors.chirpstack.local_archive.compose_commands import (
    compose_command as _compose_command,
)
from sensors.chirpstack.local_archive.nextcloud_temp_audit import (
    audit_nextcloud_temp_files as _audit_nextcloud_temp_files,
)
from common.json_helpers import load_json_object as _load_json_object_document
from common.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from common.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc
from common.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "/var/lib/postgresql/data",
}
_UPLOAD_BISYNC_PROCESS_PATTERN = "/run-ihv-upload-bisync.sh"


def _load_json_object(path: Path) -> dict[str, Any]:
    """Read one optional JSON state file, treating any failure as no state.

    A watchdog must keep checking even when its own state file is missing or corrupt,
    so an unreadable file reports as empty rather than stopping the run.
    """

    try:
        return _load_json_object_document(path)
    except (OSError, ValueError):
        return {}


def _pid_is_alive(value: Any) -> bool:
    """Return whether a positive process identifier still exists for this user."""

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


def _upload_bisync_is_running() -> bool:
    """Return whether the separate local IHV-UPLOAD bisync wrapper is active."""

    try:
        result = subprocess.run(
            ["pgrep", "-f", _UPLOAD_BISYNC_PROCESS_PATTERN],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def _restart_check(
    services: Mapping[str, Mapping[str, Any]],
    previous: Mapping[str, Any],
) -> tuple[watchdog_contracts.CheckResult, dict[str, int], dict[str, str]]:
    """Report the services that restarted since the previous check.

    Count increases and container-ID changes are recorded independently. A
    replacement can reset its count or also report an increase. Missing prior
    counts select the baseline summary. Each compared prior count is parsed once.

    Args:
        services: Current container state keyed by service name.
        previous: Counts and container IDs recorded by the previous run.

    Returns:
        The check result, the current restart counts, and the current container IDs.
    """

    current = {
        service: int(container.get("RestartCount", 0))
        for service, container in services.items()
    }
    current_ids = {
        service: str(container.get("Id", "")) for service, container in services.items()
    }
    previous_counts = previous.get("restart_counts", {})
    previous_ids = previous.get("container_ids", {})
    increases = {
        service: {"previous": previous_count, "current": count}
        for service, count in current.items()
        if service in previous_counts
        and count > (previous_count := int(previous_counts[service]))
    }
    replacements = {
        service: {"previous": str(previous_ids[service]), "current": container_id}
        for service, container_id in current_ids.items()
        if previous_ids.get(service) and container_id != previous_ids[service]
    }
    baseline = not bool(previous_counts)
    if baseline:
        summary = "restart-count baseline recorded"
    elif not increases and not replacements:
        summary = "no container restarts or replacements"
    else:
        summary = (
            f"restart increases={json.dumps(increases, sort_keys=True)}, "
            f"replacements={json.dumps(replacements, sort_keys=True)}"
        )
    return (
        watchdog_contracts.CheckResult(
            name="container-restarts",
            ok=not increases and not replacements,
            summary=summary,
            details={
                "current": current,
                "increases": increases,
                "replacements": replacements,
                "baseline": baseline,
            },
        ),
        current,
        current_ids,
    )


def _parse_disk_percent(output: str) -> int:
    """Read the utilization percentage from the last line of ``df`` output.

    Args:
        output: Complete ``df`` output.

    Returns:
        The reported utilization as a whole percentage.

    Raises:
        RuntimeError: If no percentage field appears, with the output tail attached.
    """

    fields = output.splitlines()[-1].split()
    percentages = [field for field in fields if field.endswith("%")]
    if not percentages:
        raise RuntimeError(f"could not parse disk utilization from: {output[-500:]}")
    return int(percentages[-1][:-1])


def _disk_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> watchdog_contracts.CheckResult:
    """Check host and per-service disk utilization against the configured ceiling.

    The host is measured directly and each service inside its own container, because a
    container can fill a volume the host still reports as free.

    Args:
        config: Watchdog thresholds and compose file locations.
        runner: Executor used for the in-container ``df`` calls.

    Returns:
        The check result carrying every measured percentage and the threshold.
    """

    usage = shutil.disk_usage(config.compose_directory)
    percentages = {"host": round(usage.used / usage.total * 100)}
    for service, path in DISK_PATHS.items():
        percentages[service] = _parse_disk_percent(
            runner.run(
                _compose_command(
                    config.compose_files,
                    "exec",
                    "-T",
                    service,
                    "df",
                    "-Pk",
                    path,
                )
            )
        )
    over = {
        name: value for name, value in percentages.items() if value >= config.disk_max_percent
    }
    return watchdog_contracts.CheckResult(
        name="disk-utilization",
        ok=not over,
        summary=(
            f"disk utilization {json.dumps(percentages, sort_keys=True)}; "
            f"alert threshold {config.disk_max_percent}%"
        ),
        details={"percentages": percentages, "threshold_percent": config.disk_max_percent},
    )


def _nightly_upload_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    *,
    now: datetime | None = None,
) -> watchdog_contracts.CheckResult:
    """Report failed or over-deadline nightly-upload state from the internal disk."""

    path = config.nightly_upload_state_file
    if not path.exists():
        return watchdog_contracts.CheckResult(
            name="nightly-upload",
            ok=True,
            summary="nightly upload has not published stage state yet",
            details={"state_recorded": False},
        )
    payload = _load_json_object(path)
    status = str(payload.get("status", ""))
    stage = str(payload.get("stage", ""))
    reason = str(payload.get("reason", ""))
    started_at = str(payload.get("stage_started_at", ""))
    try:
        started = _parse_aware_rfc3339_utc(started_at)
    except (TypeError, ValueError) as exc:
        return watchdog_contracts.CheckResult(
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
    process_alive = status != "running" or _pid_is_alive(payload.get("pid"))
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
    return watchdog_contracts.CheckResult(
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


def _archive_backup_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    *,
    now: datetime | None = None,
) -> watchdog_contracts.CheckResult:
    """Report a failed or overdue encrypted archive backup."""

    path = config.archive_backup_state_file
    if not path.exists():
        return watchdog_contracts.CheckResult(
            name="archive-backup",
            ok=False,
            summary="encrypted archive backup has not published state",
            details={"state_recorded": False},
        )
    payload = _load_json_object(path)
    status = str(payload.get("status", ""))
    if status == "failing":
        exit_code = payload.get("exit_code")
        return watchdog_contracts.CheckResult(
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
        return watchdog_contracts.CheckResult(
            name="archive-backup",
            ok=False,
            summary=f"encrypted archive backup has unsupported status {status!r}",
            details={"status": status},
        )
    completed_at = str(payload.get("completed_at", ""))
    try:
        completed = _parse_aware_rfc3339_utc(completed_at)
    except (TypeError, ValueError) as exc:
        return watchdog_contracts.CheckResult(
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
    return watchdog_contracts.CheckResult(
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


def _companion_backup_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    name: str,
    *,
    now: datetime | None = None,
) -> watchdog_contracts.CheckResult:
    """Check a core or service-state receipt from the same Mac backup directory."""

    path = config.archive_backup_state_file.with_name(f"chirpstack-{name}-state.json")
    if not path.exists():
        return watchdog_contracts.CheckResult(
            name=name,
            ok=False,
            summary=f"{name} has not published backup state",
            details={"state_recorded": False},
        )
    payload = _load_json_object(path)
    status = payload.get("status")
    if status != "ok":
        return watchdog_contracts.CheckResult(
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
    return watchdog_contracts.CheckResult(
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


def _checksum_audit_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    *,
    now: datetime | None = None,
) -> watchdog_contracts.CheckResult:
    """Report the independent weekly audit's failure, stall, or missing run."""

    path = config.checksum_audit_state_file
    if not path.exists():
        return watchdog_contracts.CheckResult(
            name="checksum-audit",
            ok=False,
            summary="checksum audit has not published state",
            details={"state_recorded": False},
        )
    payload = _load_json_object(path)
    status = str(payload.get("status", ""))
    reason = str(payload.get("reason", ""))
    started_at = str(payload.get("run_started_at", ""))
    try:
        started = _parse_aware_rfc3339_utc(started_at)
    except (TypeError, ValueError) as exc:
        return watchdog_contracts.CheckResult(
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
    process_alive = status != "running" or _pid_is_alive(payload.get("pid"))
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
    return watchdog_contracts.CheckResult(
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


def _nextcloud_temp_file_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    *,
    now: datetime | None = None,
) -> watchdog_contracts.CheckResult:
    """Return a cached audit, treating missing or corrupt state as an empty cache."""

    observed_at = now or datetime.now(timezone.utc)
    upload_state = _load_json_object(config.nightly_upload_state_file)
    if str(upload_state.get("status", "")).lower() == "running" and _pid_is_alive(
        upload_state.get("pid")
    ):
        return watchdog_contracts.CheckResult(
            name="nextcloud-temp-files",
            ok=True,
            summary="Nextcloud temporary-file audit deferred while nightly upload is active",
            details={
                "deferred": True,
                "reason": "nightly-upload-active",
                "upload_stage": str(upload_state.get("stage", "unknown")),
            },
        )
    if _upload_bisync_is_running():
        return watchdog_contracts.CheckResult(
            name="nextcloud-temp-files",
            ok=True,
            summary="Nextcloud temporary-file audit deferred while local bisync is active",
            details={"deferred": True, "reason": "upload-bisync-active"},
        )
    state_path = config.nextcloud_temp_audit_state_file
    payload = _load_json_object(state_path)
    cached = False
    checked_at = str(payload.get("checked_at", ""))
    try:
        last_checked = _parse_aware_rfc3339_utc(checked_at)
    except (TypeError, ValueError):
        last_checked = None
    if last_checked is not None:
        cached = (
            max(0.0, (observed_at - last_checked).total_seconds())
            < config.nextcloud_temp_audit_interval_seconds
        )

    if not cached:
        try:
            payload = _audit_nextcloud_temp_files(
                config.nextcloud_unsorted_root,
                now=observed_at,
                orphan_age_seconds=config.nextcloud_temp_orphan_age_seconds,
                confirmation_seconds=config.nextcloud_temp_audit_interval_seconds,
                previous_payload=payload,
            ).to_payload()
        except (OSError, ValueError) as exc:
            return watchdog_contracts.CheckResult(
                name="nextcloud-temp-files",
                ok=False,
                summary=f"Nextcloud temporary-file audit failed: {exc}",
                details={
                    "root": str(config.nextcloud_unsorted_root),
                    "error_type": type(exc).__name__,
                },
            )
        _write_json_object_atomically(
            state_path,
            payload,
            parent_mode=0o700,
            file_mode=0o600,
        )

    orphan_count = int(payload.get("orphan_file_count") or 0)
    group_count = int(payload.get("orphan_group_count") or 0)
    candidate_count = int(payload.get("aged_candidate_file_count") or 0)
    candidate_group_count = int(payload.get("aged_candidate_group_count") or 0)
    counterpart_count = int(payload.get("complete_counterpart_group_count") or 0)
    missing_count = int(payload.get("missing_counterpart_group_count") or 0)
    if orphan_count:
        summary = (
            f"{orphan_count} orphaned Nextcloud chunk(s) in {group_count} transfer group(s); "
            f"complete counterparts={counterpart_count}, missing counterparts={missing_count}"
        )
    elif candidate_count:
        summary = (
            "no confirmed orphaned Nextcloud chunks; "
            f"{candidate_count} aged candidate(s) in "
            f"{candidate_group_count} transfer group(s) "
            "await unchanged confirmation"
        )
    else:
        summary = (
            "no orphaned Nextcloud chunks; "
            f"active temporary files={int(payload.get('active_file_count') or 0)}"
        )
    return watchdog_contracts.CheckResult(
        name="nextcloud-temp-files",
        ok=orphan_count == 0,
        summary=summary,
        details={**payload, "cached": cached},
    )


def collect_checks(
    config: watchdog_contracts.WatchdogCheckConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> list[watchdog_contracts.CheckResult]:
    """Collect archive runtime, delivery, disk, and independent storage checks.

    Args:
        config: Validated paths and thresholds required by the check engine.
        runner: Bounded local command executor.

    Returns:
        Check results in stable alert/report order.

    Side Effects:
        Atomically records owner-only container restart observations for the next run.
    """

    services = watchdog_compose_checks.inspect_services(config, runner)
    previous = _load_json_object(config.observation_state_file)
    snapshot = watchdog_compose_checks.database_snapshot(config, runner)
    restart_check, restart_counts, container_ids = _restart_check(services, previous)
    checks = [
        watchdog_compose_checks.service_check(services, service, name)
        for service, name in (
            ("mosquitto", "primary-broker-process"),
            ("mosquitto-archive", "private-broker-process"),
            ("chirpstack-local-archive", "archive-consumer-process"),
            ("chirpstack-local-replay", "replay-worker-process"),
        )
    ]
    checks.extend(
        [
            watchdog_compose_checks.bridge_check(config, runner),
            watchdog_compose_checks.receipt_check(
                snapshot,
                "application",
                config.receipt_max_age_seconds,
            ),
            watchdog_compose_checks.receipt_check(
                snapshot,
                "gateway",
                config.receipt_max_age_seconds,
            ),
            watchdog_compose_checks.qos_check(snapshot, config.qos_cutoff),
            watchdog_compose_checks.backlog_check(snapshot, config),
            restart_check,
            _disk_check(config, runner),
            _nextcloud_temp_file_check(config),
            _nightly_upload_check(config),
            _archive_backup_check(config),
            _companion_backup_check(config, "core-backup"),
            _companion_backup_check(config, "service-state-backup"),
            _checksum_audit_check(config),
        ]
    )
    _write_json_object_atomically(
        config.observation_state_file,
        {
            "version": 1,
            "observed_at": _utc_now_iso_offset(),
            "restart_counts": restart_counts,
            "container_ids": container_ids,
        },
        parent_mode=0o700,
        file_mode=0o600,
    )
    return checks


__all__ = ["collect_checks"]
