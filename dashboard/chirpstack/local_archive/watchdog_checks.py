"""Collect Mac Studio archive host and state checks without alert or CLI policy."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any, Mapping

from dashboard.chirpstack.local_archive import watchdog_compose_checks
from dashboard.chirpstack.local_archive import watchdog_contracts
from scripts.json_helpers import load_json_object as _load_json_object_document
from scripts.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from scripts.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc


DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "/var/lib/postgresql/data",
}


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        return _load_json_object_document(path)
    except (OSError, json.JSONDecodeError, ValueError):
        return {}


def _restart_check(
    services: Mapping[str, Mapping[str, Any]],
    previous: Mapping[str, Any],
) -> tuple[watchdog_contracts.CheckResult, dict[str, int], dict[str, str]]:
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
        service: {"previous": int(previous_counts[service]), "current": count}
        for service, count in current.items()
        if service in previous_counts and count > int(previous_counts[service])
    }
    replacements = {
        service: {"previous": str(previous_ids[service]), "current": container_id}
        for service, container_id in current_ids.items()
        if previous_ids.get(service) and container_id != previous_ids[service]
    }
    baseline = not bool(previous_counts)
    summary = (
        "restart-count baseline recorded"
        if baseline
        else (
            "no container restarts or replacements"
            if not increases and not replacements
            else (
                f"restart increases={json.dumps(increases, sort_keys=True)}, "
                f"replacements={json.dumps(replacements, sort_keys=True)}"
            )
        )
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
    fields = output.splitlines()[-1].split()
    percentages = [field for field in fields if field.endswith("%")]
    if not percentages:
        raise RuntimeError(f"could not parse disk utilization from: {output[-500:]}")
    return int(percentages[-1][:-1])


def _disk_check(
    config: watchdog_contracts.WatchdogCheckConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> watchdog_contracts.CheckResult:
    usage = shutil.disk_usage(config.compose_directory)
    percentages = {"host": round(usage.used / usage.total * 100)}
    for service, path in DISK_PATHS.items():
        percentages[service] = _parse_disk_percent(
            runner.run(
                watchdog_compose_checks.compose_command(
                    config,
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
    ok = (
        valid_status and status != "failing" and (status == "ok" or age_seconds <= maximum_age)
    )
    if not valid_status:
        summary = f"nightly upload state has unsupported status {status!r}"
    elif status == "failing":
        summary = f"nightly upload failed during {stage}: {reason or 'no reason recorded'}"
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
        },
    )


def collect_checks(
    config: watchdog_contracts.WatchdogCheckConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> list[watchdog_contracts.CheckResult]:
    """Collect archive runtime, delivery, disk, and nightly-upload checks.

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
        watchdog_compose_checks.service_check(
            services,
            "mosquitto",
            "primary-broker-process",
        ),
        watchdog_compose_checks.service_check(
            services,
            "mosquitto-archive",
            "private-broker-process",
        ),
        watchdog_compose_checks.service_check(
            services,
            "chirpstack-local-archive",
            "archive-consumer-process",
        ),
        watchdog_compose_checks.service_check(
            services,
            "chirpstack-local-replay",
            "replay-worker-process",
        ),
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
        _nightly_upload_check(config),
    ]
    _write_json_object_atomically(
        config.observation_state_file,
        {
            "version": 1,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "restart_counts": restart_counts,
            "container_ids": container_ids,
        },
        parent_mode=0o700,
        file_mode=0o600,
    )
    return checks


__all__ = ["collect_checks"]
