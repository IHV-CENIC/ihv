"""Collect ordered archive checks and maintain host observations and audit caches.

Compose runtime checks and persisted upload, backup, and audit checks have direct
owners. This module checks restarts, disk use, and Nextcloud temporary files, then
records restart observations for the next run without alert or CLI policy.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import shutil
import subprocess
from typing import Any, Mapping

from k8s.monitoring import monitor_checks
from sensors.chirpstack.local_archive import watchdog_compose_checks
from sensors.chirpstack.local_archive import watchdog_contracts
from sensors.chirpstack.local_archive import watchdog_delivery_checks
from sensors.chirpstack.local_archive import media_folder_checks
from sensors.chirpstack.local_archive import media_sidecars
from sensors.chirpstack.local_archive import watchdog_media_landing
from sensors.chirpstack.local_archive import watchdog_nextcloud_push
from sensors.chirpstack.local_archive import watchdog_state_checks
from sensors.chirpstack.local_archive.compose_commands import (
    compose_command as _compose_command,
)
from sensors.chirpstack.local_archive.nextcloud_temp_audit import (
    audit_nextcloud_temp_files as _audit_nextcloud_temp_files,
)
from common.io.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "PGDATA",
}
_UPLOAD_BISYNC_PROCESS_PATTERN = "/run-ihv-upload-bisync.sh"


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
) -> tuple[monitor_checks.CheckResult, dict[str, int], dict[str, str]]:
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
        monitor_checks.CheckResult(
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
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> monitor_checks.CheckResult:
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
                    *(
                        ("sh", "-c", 'df -Pk "${PGDATA:?PGDATA is required}"')
                        if service == "postgres"
                        else ("df", "-Pk", path)
                    ),
                )
            )
        )
    over = {
        name: value for name, value in percentages.items() if value >= config.disk_max_percent
    }
    return monitor_checks.CheckResult(
        name="disk-utilization",
        ok=not over,
        summary=(
            f"disk utilization {json.dumps(percentages, sort_keys=True)}; "
            f"alert threshold {config.disk_max_percent}%"
        ),
        details={"percentages": percentages, "threshold_percent": config.disk_max_percent},
    )


_NEXTCLOUD_DEFERRAL_CAUSES = {
    "nightly-upload-active": "nightly upload is active",
    "upload-bisync-active": "local bisync is active",
}


def _nextcloud_audit_deferral(
    config: watchdog_contracts.WatchdogConfig,
) -> dict[str, Any] | None:
    """Return why a fresh Nextcloud tree scan must wait, or ``None`` when it can run.

    Args:
        config: Location of the nightly-upload state file.

    Returns:
        Deferral details with the reason, or ``None`` when no live upload or bisync
        process uses the tree. A stale upload state with a dead process does not defer.
    """

    upload_state = watchdog_state_checks.load_state(config.nightly_upload_state_file)
    if str(
        upload_state.get("status", "")
    ).lower() == "running" and watchdog_state_checks.pid_is_alive(upload_state.get("pid")):
        return {
            "deferred": True,
            "reason": "nightly-upload-active",
            "upload_stage": str(upload_state.get("stage", "unknown")),
        }
    if _upload_bisync_is_running():
        return {"deferred": True, "reason": "upload-bisync-active"}
    return None


def _nextcloud_temp_file_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Return a cached Nextcloud audit or scan and record a fresh observation.

    Live nightly-upload and bisync processes defer the tree scan. A deferral repeats the
    verdict of the last audit, so a busy tree never reads as a recovery. Missing or
    corrupt audit state acts as an empty cache. A fresh scan records owner-only state.

    Args:
        config: Upload state, Nextcloud tree, cache path, and audit thresholds.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with audit counts and cache status. A deferral adds its reason,
        and without a previous audit it passes. A scan failure returns a failed
        result. Confirmed orphaned chunks fail.

    Raises:
        OSError: If the fresh audit state cannot be written atomically.
    """

    observed_at = now or datetime.now(timezone.utc)
    state_path = config.nextcloud_temp_audit_state_file
    payload = watchdog_state_checks.load_state(state_path)
    try:
        last_checked = _parse_aware_rfc3339_utc(str(payload.get("checked_at", "")))
    except (TypeError, ValueError):
        last_checked = None

    deferral = _nextcloud_audit_deferral(config)
    if deferral is not None:
        wait = f"audit deferred while {_NEXTCLOUD_DEFERRAL_CAUSES[deferral['reason']]}"
        if last_checked is None:
            return monitor_checks.CheckResult(
                name="nextcloud-temp-files",
                ok=True,
                summary=f"Nextcloud temporary-file {wait}",
                details=deferral,
            )
        last = _nextcloud_audit_result(payload, cached=True)
        return monitor_checks.CheckResult(
            name=last.name,
            ok=last.ok,
            summary=f"{last.summary}; fresh {wait}",
            details={**last.details, **deferral},
        )

    cached = (
        last_checked is not None
        and max(0.0, (observed_at - last_checked).total_seconds())
        < config.nextcloud_temp_audit_interval_seconds
    )
    if not cached:
        sidecars = media_sidecars.SidecarIndex()
        try:
            payload = _audit_nextcloud_temp_files(
                config.nextcloud_roots,
                now=observed_at,
                orphan_age_seconds=config.nextcloud_temp_orphan_age_seconds,
                confirmation_seconds=config.nextcloud_temp_audit_interval_seconds,
                previous_payload=payload,
                visit=sidecars.visit,
            ).to_payload()
        except (OSError, ValueError) as exc:
            return monitor_checks.CheckResult(
                name="nextcloud-temp-files",
                ok=False,
                summary=f"Nextcloud temporary-file audit failed: {exc}",
                details={
                    "roots": [str(root) for root in config.nextcloud_roots],
                    "error_type": type(exc).__name__,
                },
            )
        _write_json_object_atomically(
            config.media_sidecar_state_file,
            sidecars.payload(observed_at),
            parent_mode=0o700,
            file_mode=0o600,
        )
        _write_json_object_atomically(
            state_path,
            payload,
            parent_mode=0o700,
            file_mode=0o600,
        )
    return _nextcloud_audit_result(payload, cached=cached)


def _nextcloud_audit_result(
    payload: Mapping[str, Any], *, cached: bool
) -> monitor_checks.CheckResult:
    """Turn one stored audit payload into the check verdict.

    Args:
        payload: Audit counts as written to the audit state file.
        cached: Whether the payload comes from an earlier audit.

    Returns:
        A failed result when the audit confirmed orphaned chunks, else a passed result
        that names any aged candidates still awaiting confirmation.
    """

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
    return monitor_checks.CheckResult(
        name="nextcloud-temp-files",
        ok=orphan_count == 0,
        summary=summary,
        details={**payload, "cached": cached},
    )


def collect_checks(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> list[monitor_checks.CheckResult]:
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
    previous = watchdog_state_checks.load_state(config.observation_state_file)
    snapshot = watchdog_compose_checks.database_snapshot(config, runner)
    deliveries = watchdog_delivery_checks.delivery_snapshot(config, runner)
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
            *watchdog_delivery_checks.delivery_checks(deliveries),
            restart_check,
            _disk_check(config, runner),
            _nextcloud_temp_file_check(config),
            media_sidecars.media_sidecar_check(config),
            media_folder_checks.media_trash_check(config),
            media_folder_checks.media_hold_check(config),
            watchdog_state_checks.nightly_upload_check(config),
            watchdog_media_landing.media_landing_check(config),
            watchdog_nextcloud_push.nextcloud_push_check(config),
            watchdog_state_checks.archive_backup_check(config),
            watchdog_state_checks.companion_backup_check(config, "core-backup"),
            watchdog_state_checks.companion_backup_check(config, "service-state-backup"),
            watchdog_state_checks.checksum_audit_check(config),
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
