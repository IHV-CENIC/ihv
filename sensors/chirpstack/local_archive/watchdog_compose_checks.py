"""Collect and evaluate Compose-owned Mac archive watchdog observations."""

from __future__ import annotations

import json
from typing import Any, Mapping

from k8s.monitoring import monitor_checks
from sensors.chirpstack.local_archive import watchdog_contracts
from sensors.chirpstack.local_archive.compose_commands import (
    compose_command as _compose_command,
)
from common.io.json_helpers import mapping_or_empty as _mapping


MONITORED_SERVICES = (
    "mosquitto",
    "mosquitto-archive",
    "chirpstack-local-archive",
    "chirpstack-local-replay",
    "postgres",
)


def inspect_services(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> dict[str, Mapping[str, Any]]:
    """Capture the monitored Compose containers keyed by service name.

    Args:
        config: Validated Compose project configuration.
        runner: Bounded command executor.

    Returns:
        Docker inspection documents keyed by monitored service name.

    Raises:
        RuntimeError: If Compose returns no monitored container identifiers.
        json.JSONDecodeError: If Docker inspection output is not valid JSON.
    """

    ids = runner.run(
        _compose_command(config.compose_files, "ps", "-q", *MONITORED_SERVICES)
    ).splitlines()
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


def service_check(
    services: Mapping[str, Mapping[str, Any]],
    service: str,
    name: str,
) -> monitor_checks.CheckResult:
    """Evaluate one monitored container's running state.

    Args:
        services: Docker inspection documents keyed by service name.
        service: Compose service to evaluate.
        name: Stable transition-alert identity.

    Returns:
        A credential-free service health result.
    """

    container = _mapping(services.get(service))
    state = container.get("State", {})
    running = bool(state.get("Running"))
    status = str(state.get("Status", "missing"))
    return monitor_checks.CheckResult(
        name=name,
        ok=running,
        summary=f"{service} is {status}",
        details={"service": service, "running": running, "status": status},
    )


def bridge_check(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> monitor_checks.CheckResult:
    """Evaluate the primary-to-private MQTT bridge retained state.

    Args:
        config: Validated Compose project configuration.
        runner: Bounded command executor.

    Returns:
        The retained bridge-state health result.
    """

    topic = "$SYS/broker/connection/ihv-archive-bridge/state"
    output = runner.run(
        _compose_command(
            config.compose_files,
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
    return monitor_checks.CheckResult(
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


def archive_query(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
    sql: str,
) -> Any:
    """Run one SQL statement in the archive database and parse its single JSON value.

    Args:
        config: Compose project configuration.
        runner: Bounded command executor.
        sql: Statement whose only output is one JSON value.

    Returns:
        The parsed JSON value.

    Raises:
        json.JSONDecodeError: If PostgreSQL output is not valid JSON.
    """

    output = runner.run(
        _compose_command(
            config.compose_files,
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
    return json.loads(output)


def database_snapshot(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> dict[str, float | int]:
    """Capture receipt, QoS, and delivery-backlog metrics in one query.

    Args:
        config: Validated QoS cutoff and Compose project configuration.
        runner: Bounded command executor.

    Returns:
        Numeric archive database metrics keyed by stable field name.

    Raises:
        RuntimeError: If PostgreSQL does not return a JSON object.
        json.JSONDecodeError: If PostgreSQL output is not valid JSON.
    """

    sql = DATABASE_SNAPSHOT_SQL.replace("__QOS_CUTOFF__", config.qos_cutoff)
    value = archive_query(config, runner, sql)
    if not isinstance(value, dict):
        raise RuntimeError("archive database snapshot was not a JSON object")
    return {str(key): number for key, number in value.items()}


def receipt_check(
    snapshot: Mapping[str, Any],
    kind: str,
    maximum: float,
) -> monitor_checks.CheckResult:
    """Evaluate application or gateway receipt freshness.

    Args:
        snapshot: Captured archive database metrics.
        kind: Receipt family, either application or gateway.
        maximum: Maximum accepted receipt age in seconds.

    Returns:
        A receipt-freshness health result.
    """

    age = float(snapshot[f"{kind}_age_seconds"])
    ok = 0 <= age <= maximum
    return monitor_checks.CheckResult(
        name=f"{kind}-receipt-freshness",
        ok=ok,
        summary=f"latest {kind} receipt is {age:.1f}s old (limit {maximum:.0f}s)",
        details={"age_seconds": age, "maximum_age_seconds": maximum},
    )


def qos_check(
    snapshot: Mapping[str, Any],
    cutoff: str,
) -> monitor_checks.CheckResult:
    """Evaluate the post-rollout durable MQTT QoS contract.

    Args:
        snapshot: Captured archive database metrics.
        cutoff: Timezone-qualified durable QoS rollout boundary.

    Returns:
        A combined application/gateway QoS health result.
    """

    application = int(snapshot["application_qos0_after_cutoff"])
    gateway = int(snapshot["gateway_qos0_after_cutoff"])
    return monitor_checks.CheckResult(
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


def backlog_check(
    snapshot: Mapping[str, Any],
    config: watchdog_contracts.WatchdogConfig,
) -> monitor_checks.CheckResult:
    """Evaluate outstanding delivery count, age, and blocked rows.

    Args:
        snapshot: Captured archive database metrics.
        config: Validated backlog thresholds.

    Returns:
        A combined delivery-backlog health result.
    """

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
    return monitor_checks.CheckResult(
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


__all__ = [
    "DATABASE_SNAPSHOT_SQL",
    "MONITORED_SERVICES",
    "archive_query",
    "backlog_check",
    "bridge_check",
    "database_snapshot",
    "inspect_services",
    "qos_check",
    "receipt_check",
    "service_check",
]
