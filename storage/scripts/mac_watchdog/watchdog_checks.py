"""Collect ordered archive checks and maintain host observations.

Compose runtime checks and persisted upload, backup, and audit checks have direct
owners. The Nextcloud temporary-file check reads the verdict of its own LaunchAgent, so
its tree scan never delays the heartbeat. This module checks restarts and disk use, then
records restart observations for the next run without alert or CLI policy.
"""

from __future__ import annotations

import json
import shutil
from typing import Any, Mapping

from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_compose_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog import watchdog_delivery_checks
from storage.scripts.mac_watchdog import media_folder_checks
from storage.scripts.mac_watchdog import media_sidecars
from storage.scripts.mac_watchdog import watchdog_media_landing
from storage.scripts.mac_watchdog import watchdog_nextcloud_audit
from storage.scripts.mac_watchdog import watchdog_nextcloud_push
from storage.scripts.mac_watchdog import watchdog_upload_bisync
from storage.scripts.mac_watchdog import watchdog_archive_parity
from storage.scripts.mac_watchdog import watchdog_state_checks
from sensors.chirpstack.local_archive.compose_commands import (
    compose_command as _compose_command,
)
from common.io.json_helpers import (
    load_json_object_or_empty,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "PGDATA",
}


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
    previous = load_json_object_or_empty(config.observation_state_file)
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
            watchdog_nextcloud_audit.result_check(config),
            media_sidecars.media_sidecar_check(config),
            media_folder_checks.media_trash_check(config),
            media_folder_checks.media_hold_check(config),
            watchdog_state_checks.nightly_upload_check(config),
            watchdog_media_landing.media_landing_check(config),
            watchdog_nextcloud_push.nextcloud_push_check(config),
            watchdog_upload_bisync.upload_bisync_check(config),
            watchdog_archive_parity.archive_parity_check(config),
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
