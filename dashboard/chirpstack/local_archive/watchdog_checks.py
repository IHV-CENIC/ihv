"""Collect Mac Studio archive runtime checks without alert or CLI policy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any, Mapping, Protocol, Sequence

from scripts.json_helpers import load_json_object as _load_json_object_document
from scripts.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from scripts.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc


MONITORED_SERVICES = (
    "mosquitto",
    "mosquitto-archive",
    "chirpstack-local-archive",
    "chirpstack-local-replay",
    "postgres",
)
DISK_PATHS = {
    "mosquitto": "/mosquitto/data",
    "mosquitto-archive": "/mosquitto/data",
    "postgres": "/var/lib/postgresql/data",
}


@dataclass(frozen=True)
class CheckResult:
    """Represent one stable watchdog check and its current health.

    Attributes:
        name: Stable transition-alert identity for the check.
        ok: Whether the current observation satisfies its contract.
        summary: Credential-free human-readable observation summary.
        details: Structured credential-free evidence for diagnostics.
    """

    name: str
    ok: bool
    summary: str
    details: Mapping[str, Any]


class _WatchdogCheckConfig(Protocol):
    """Provide the configuration fields consumed by the check engine."""

    @property
    def compose_directory(self) -> Path:
        """Return the local Compose project directory."""

        ...

    @property
    def compose_files(self) -> tuple[Path, ...]:
        """Return the ordered Compose project files."""

        ...

    @property
    def qos_cutoff(self) -> str:
        """Return the timezone-qualified durable QoS cutoff."""

        ...

    @property
    def receipt_max_age_seconds(self) -> float:
        """Return the receipt freshness limit."""

        ...

    @property
    def backlog_max_age_seconds(self) -> float:
        """Return the oldest outstanding-delivery limit."""

        ...

    @property
    def backlog_max_count(self) -> int:
        """Return the outstanding-delivery count limit."""

        ...

    @property
    def disk_max_percent(self) -> int:
        """Return the disk utilization alert threshold."""

        ...

    @property
    def observation_state_file(self) -> Path:
        """Return the restart-observation state path."""

        ...

    @property
    def nightly_upload_state_file(self) -> Path:
        """Return the internal-disk nightly-upload stage state path."""

        ...

    @property
    def nightly_upload_reconcile_max_age_seconds(self) -> float:
        """Return the alert deadline for active pre-upload reconciliation."""

        ...

    @property
    def nightly_upload_max_age_seconds(self) -> float:
        """Return the alert deadline for every other active upload stage."""

        ...


class _CommandExecutor(Protocol):
    """Provide the bounded command interface consumed by watchdog checks."""

    def run(self, command: Sequence[str]) -> str:
        """Run one command and return its standard output."""

        ...


def _compose_command(config: _WatchdogCheckConfig, *arguments: str) -> list[str]:
    command = ["docker", "compose"]
    for compose_file in config.compose_files:
        command.extend(("-f", str(compose_file)))
    command.extend(arguments)
    return command


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        return _load_json_object_document(path)
    except (OSError, json.JSONDecodeError, ValueError):
        return {}


def _inspect_services(
    config: _WatchdogCheckConfig,
    runner: _CommandExecutor,
) -> dict[str, Mapping[str, Any]]:
    ids = runner.run(_compose_command(config, "ps", "-q", *MONITORED_SERVICES)).splitlines()
    if not ids:
        raise RuntimeError("Docker Compose returned no monitored containers")
    inspected = json.loads(runner.run(("docker", "inspect", *ids)))
    services: dict[str, Mapping[str, Any]] = {}
    for container in inspected:
        labels = container.get("Config", {}).get("Labels", {})
        service = labels.get("com.docker.compose.service")
        if service in MONITORED_SERVICES:
            services[str(service)] = container
    return services


def _service_check(
    services: Mapping[str, Mapping[str, Any]],
    service: str,
    name: str,
) -> CheckResult:
    container = services.get(service, {})
    state = container.get("State", {}) if isinstance(container, Mapping) else {}
    running = bool(state.get("Running"))
    status = str(state.get("Status", "missing"))
    return CheckResult(
        name=name,
        ok=running,
        summary=f"{service} is {status}",
        details={"service": service, "running": running, "status": status},
    )


def _bridge_check(
    config: _WatchdogCheckConfig,
    runner: _CommandExecutor,
) -> CheckResult:
    topic = "$SYS/broker/connection/ihv-archive-bridge/state"
    output = runner.run(
        _compose_command(
            config,
            "exec",
            "-T",
            "mosquitto",
            "mosquitto_sub",
            "-h",
            "localhost",
            "-t",
            topic,
            "-C",
            "1",
            "-W",
            "5",
        )
    )
    state = output.splitlines()[-1].strip() if output else ""
    return CheckResult(
        name="mqtt-bridge",
        ok=state == "1",
        summary=f"primary-to-private bridge state is {state or 'missing'}",
        details={"topic": topic, "state": state or None},
    )


DATABASE_SNAPSHOT_SQL = """
select json_build_object(
  'application_age_seconds', coalesce(
    extract(epoch from clock_timestamp() - max(captured_at)), -1
  ),
  'gateway_age_seconds', coalesce((
    select extract(epoch from clock_timestamp() - max(captured_at))
    from ihv_archive.gateway_frames
  ), -1),
  'application_qos0_after_cutoff', count(*) filter (
    where mqtt_qos = 0 and captured_at >= '__QOS_CUTOFF__'::timestamptz
  ),
  'gateway_qos0_after_cutoff', (
    select count(*) from ihv_archive.gateway_frames
    where mqtt_qos = 0 and captured_at >= '__QOS_CUTOFF__'::timestamptz
  ),
  'pending', (select count(*) from ihv_archive.deliveries where status = 'pending'),
  'in_progress', (select count(*) from ihv_archive.deliveries where status = 'in_progress'),
  'blocked', (select count(*) from ihv_archive.deliveries where status = 'blocked'),
  'outstanding', (
    select count(*) from ihv_archive.deliveries
    where status in ('pending', 'in_progress', 'blocked')
  ),
  'oldest_outstanding_age_seconds', coalesce((
    select extract(epoch from now() - min(created_at))
    from ihv_archive.deliveries
    where status in ('pending', 'in_progress', 'blocked')
  ), 0)
) from ihv_archive.application_events;
""".strip()


def _database_snapshot(
    config: _WatchdogCheckConfig,
    runner: _CommandExecutor,
) -> dict[str, float | int]:
    sql = DATABASE_SNAPSHOT_SQL.replace("__QOS_CUTOFF__", config.qos_cutoff)
    output = runner.run(
        _compose_command(
            config,
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            (
                'psql -X -A -t --username "$POSTGRES_USER" '
                '--dbname chirpstack_integration --command "$1"'
            ),
            "watchdog-psql",
            sql,
        )
    )
    value = json.loads(output)
    if not isinstance(value, dict):
        raise RuntimeError("archive database snapshot was not a JSON object")
    return {str(key): number for key, number in value.items()}


def _receipt_check(snapshot: Mapping[str, Any], kind: str, maximum: float) -> CheckResult:
    age = float(snapshot[f"{kind}_age_seconds"])
    ok = 0 <= age <= maximum
    return CheckResult(
        name=f"{kind}-receipt-freshness",
        ok=ok,
        summary=f"latest {kind} receipt is {age:.1f}s old (limit {maximum:.0f}s)",
        details={"age_seconds": age, "maximum_age_seconds": maximum},
    )


def _qos_check(snapshot: Mapping[str, Any], cutoff: str) -> CheckResult:
    application = int(snapshot["application_qos0_after_cutoff"])
    gateway = int(snapshot["gateway_qos0_after_cutoff"])
    return CheckResult(
        name="post-rollout-qos",
        ok=application == 0 and gateway == 0,
        summary=(
            f"QoS-0 receipts since {cutoff}: application={application}, gateway={gateway}"
        ),
        details={
            "cutoff": cutoff,
            "application_qos0": application,
            "gateway_qos0": gateway,
        },
    )


def _backlog_check(
    snapshot: Mapping[str, Any],
    config: _WatchdogCheckConfig,
) -> CheckResult:
    pending = int(snapshot["pending"])
    in_progress = int(snapshot["in_progress"])
    blocked = int(snapshot["blocked"])
    outstanding = int(snapshot["outstanding"])
    oldest = float(snapshot["oldest_outstanding_age_seconds"])
    ok = (
        blocked == 0
        and outstanding <= config.backlog_max_count
        and oldest <= config.backlog_max_age_seconds
    )
    return CheckResult(
        name="delivery-backlog",
        ok=ok,
        summary=(
            f"deliveries pending={pending}, in_progress={in_progress}, blocked={blocked}, "
            f"outstanding={outstanding}, oldest={oldest:.1f}s"
        ),
        details={
            "pending": pending,
            "in_progress": in_progress,
            "blocked": blocked,
            "outstanding": outstanding,
            "oldest_age_seconds": oldest,
            "maximum_count": config.backlog_max_count,
            "maximum_age_seconds": config.backlog_max_age_seconds,
        },
    )


def _restart_check(
    services: Mapping[str, Mapping[str, Any]],
    previous: Mapping[str, Any],
) -> tuple[CheckResult, dict[str, int], dict[str, str]]:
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
        CheckResult(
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
    config: _WatchdogCheckConfig,
    runner: _CommandExecutor,
) -> CheckResult:
    usage = shutil.disk_usage(config.compose_directory)
    percentages = {"host": round(usage.used / usage.total * 100)}
    for service, path in DISK_PATHS.items():
        percentages[service] = _parse_disk_percent(
            runner.run(_compose_command(config, "exec", "-T", service, "df", "-Pk", path))
        )
    over = {
        name: value for name, value in percentages.items() if value >= config.disk_max_percent
    }
    return CheckResult(
        name="disk-utilization",
        ok=not over,
        summary=(
            f"disk utilization {json.dumps(percentages, sort_keys=True)}; "
            f"alert threshold {config.disk_max_percent}%"
        ),
        details={"percentages": percentages, "threshold_percent": config.disk_max_percent},
    )


def _nightly_upload_check(
    config: _WatchdogCheckConfig,
    *,
    now: datetime | None = None,
) -> CheckResult:
    """Report failed or over-deadline nightly-upload state from the internal disk."""

    path = config.nightly_upload_state_file
    if not path.exists():
        return CheckResult(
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
        return CheckResult(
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
    return CheckResult(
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
    config: _WatchdogCheckConfig,
    runner: _CommandExecutor,
) -> list[CheckResult]:
    """Collect archive runtime, delivery, disk, and nightly-upload checks.

    Args:
        config: Validated paths and thresholds required by the check engine.
        runner: Bounded local command executor.

    Returns:
        Check results in stable alert/report order.

    Side Effects:
        Atomically records owner-only container restart observations for the next run.
    """

    services = _inspect_services(config, runner)
    previous = _load_json_object(config.observation_state_file)
    snapshot = _database_snapshot(config, runner)
    restart_check, restart_counts, container_ids = _restart_check(services, previous)
    checks = [
        _service_check(services, "mosquitto", "primary-broker-process"),
        _service_check(services, "mosquitto-archive", "private-broker-process"),
        _service_check(services, "chirpstack-local-archive", "archive-consumer-process"),
        _service_check(services, "chirpstack-local-replay", "replay-worker-process"),
        _bridge_check(config, runner),
        _receipt_check(snapshot, "application", config.receipt_max_age_seconds),
        _receipt_check(snapshot, "gateway", config.receipt_max_age_seconds),
        _qos_check(snapshot, config.qos_cutoff),
        _backlog_check(snapshot, config),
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


__all__ = ["CheckResult", "collect_checks"]
