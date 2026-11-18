"""Execute, verify and report complete ThingsBoard-to-Influx fleet backfills.

Own source orchestration, database lifetime, optional writes, identity verification
and credential-free report assembly over one private plan. Matched source reads and
per-device reports share the open-connection context. CLI persistence, source
queries, packet policy and Influx transport retain independent owners."""

from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Sequence
import psycopg2
from sensors.chirpstack.client import load_settings
from sensors.influxdb import fleet_backfill_reconciliation as _fleet_reconciliation
from sensors.influxdb.fleet_backfill_contracts import validated_backfill_window
from sensors.influxdb.fleet_backfill_influx import write_points
from sensors.influxdb.fleet_backfill_packets import build_packets
from sensors.influxdb.fleet_backfill_planning import PlannedPoint, plan_missing_points
from sensors.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_thingsboard_devices,
    read_telemetry_rows,
    telemetry_key_ids,
)
from common.values.summary_values import sorted_string_counts as _sorted_string_counts
from common.values.time_helpers import format_unix_timestamp_ms, utc_now_iso

if TYPE_CHECKING:
    from sensors.influxdb.fleet_backfill_contracts import FleetBackfillSettings
    from sensors.influxdb.fleet_backfill_sources import ChirpStackTarget


def execute_fleet_backfill(
    settings: FleetBackfillSettings, token: str, tb_password: str
) -> dict[str, Any]:
    """Plan or apply a fleet backfill and return its credential-free report.

    Args:
        settings: Live service, time-window, batching, and mutation settings.
        token: InfluxDB token authorized for the requested reads and optional writes.
        tb_password: ThingsBoard PostgreSQL password.

    Returns:
        Stable report describing source correlation, planned points, writes, and verification.

    Raises:
        ValueError: If the window or mutation mode is invalid, source data violates its typed
            contract, InfluxDB rejects a write, or post-write identity verification fails.
        OSError: If ChirpStack settings or a live HTTP request cannot be read.
        psycopg2.Error: If ThingsBoard connection or source queries fail.
    """
    start_ms, end_ms = validated_backfill_window(settings)
    connection = psycopg2.connect(
        host=settings.tb_host,
        port=settings.tb_port,
        dbname=settings.tb_db,
        user=settings.tb_user,
        password=tb_password,
        connect_timeout=20,
    )
    try:
        plan = _plan_backfill(settings, token, connection, start_ms=start_ms, end_ms=end_ms)
    finally:
        connection.close()
    statuses, remaining_after_write = _apply_planned_points(
        settings, token, plan.points, start_ms=start_ms, end_ms=end_ms
    )
    return _build_fleet_backfill_report(
        settings,
        plan,
        start_ms=start_ms,
        end_ms=end_ms,
        statuses=statuses,
        remaining_after_write=remaining_after_write,
    )


@dataclass(frozen=True)
class _BackfillPlan:
    """Everything one open ThingsBoard connection produced.

    Attributes:
        targets: Selected ChirpStack devices, in inventory order.
        source_matches: Targets matched to their ThingsBoard source identities.
        missing_sources: Targets with no matching ThingsBoard source.
        points: Points the plan would write.
        device_reports: Per-device planning evidence for the report.
    """

    targets: list[ChirpStackTarget]
    source_matches: dict[ChirpStackTarget, str]
    missing_sources: list[str]
    points: list[PlannedPoint]
    device_reports: list[dict[str, Any]]


def _plan_backfill(
    settings: FleetBackfillSettings, token: str, connection: Any, *, start_ms: int, end_ms: int
) -> _BackfillPlan:
    """Read every source the plan needs while the database connection is open.

    All source reads finish here so the caller can close the connection before the
    write phase. A long Influx write does not hold a ThingsBoard connection.

    Args:
        settings: Live service, time-window, batching, and mutation settings.
        token: InfluxDB token authorized for the reads.
        connection: Open ThingsBoard database connection.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Inclusive source window end in Unix milliseconds.

    Returns:
        The selected targets, their source matches, and the planned points.

    Raises:
        ValueError: If a selected device is absent from ChirpStack, or source data
            violates its typed contract.
    """
    targets = _selected_targets(settings)
    source_matches, missing_sources = match_sources(
        targets, read_thingsboard_devices(connection)
    )
    telemetry_keys = telemetry_key_ids(connection)
    frames = _fleet_reconciliation.read_fleet_frame_times(
        settings, token, start_ms=start_ms, end_ms=end_ms
    )
    presence = _fleet_reconciliation.read_fleet_payload_presence(
        settings, token, start_ms=start_ms, end_ms=end_ms
    )
    presence = set() if settings.replay_existing else presence
    points: list[PlannedPoint] = []
    device_reports: list[dict[str, Any]] = []
    for target in targets:
        device_id = source_matches.get(target)
        if device_id is None:
            continue
        source_start = (
            0 if target.device_name in _fleet_reconciliation.FULL_HISTORY_DEVICES else start_ms
        )
        packets, source_stats = build_packets(
            target,
            read_telemetry_rows(
                connection,
                device_id=device_id,
                key_ids=telemetry_keys,
                start_ms=source_start,
                end_ms=end_ms,
            ),
        )
        source_points, plan_stats = plan_missing_points(
            packets,
            frame_times=frames,
            payload_presence=presence,
        )
        points.extend(source_points)
        device_reports.append(
            {
                "application_name": target.application_name,
                "device_name": target.device_name,
                "dev_eui": target.dev_eui,
                "source_start": format_unix_timestamp_ms(source_start),
                "planned_measurements": _sorted_string_counts(
                    point.measurement for point in source_points
                ),
                **source_stats,
                **plan_stats,
            }
        )
    return _BackfillPlan(
        targets=targets,
        source_matches=source_matches,
        missing_sources=missing_sources,
        points=points,
        device_reports=device_reports,
    )


def _selected_targets(settings: FleetBackfillSettings) -> list[ChirpStackTarget]:
    """Discover the ChirpStack fleet and narrow it to the requested devices.

    An unknown device name fails here rather than silently backfilling a smaller
    fleet than the operator asked for.

    Args:
        settings: Live service settings naming the ChirpStack environment and any
            requested device names.

    Returns:
        The selected targets, in ChirpStack inventory order.

    Raises:
        ValueError: If a requested device name is absent from the inventory.
        OSError: If the ChirpStack settings cannot be read.
    """
    targets = discover_chirpstack_targets(load_settings(settings.chirpstack_env))
    if not settings.device_names:
        return targets
    requested = set(settings.device_names)
    targets = [target for target in targets if target.device_name in requested]
    selected = {target.device_name for target in targets}
    if selected != requested:
        raise ValueError(
            f"ChirpStack inventory has no selected devices: {sorted(requested - selected)}"
        )
    return targets


def _apply_planned_points(
    settings: FleetBackfillSettings,
    token: str,
    points: list[PlannedPoint],
    *,
    start_ms: int,
    end_ms: int,
) -> tuple[list[int], list[PlannedPoint] | None]:
    """Write the planned points and prove every one of them landed.

    A dry run writes nothing and reports no audit. An apply re-reads payload presence
    after the write and fails if any planned point is still missing, so a partially
    accepted write can never be reported as a complete backfill.

    Args:
        settings: Live service, batching, and mutation settings.
        token: InfluxDB token authorized for the writes and the audit read.
        points: Points the plan produced.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Inclusive source window end in Unix milliseconds.

    Returns:
        The accepted write statuses, and the still-missing points. The missing list
        is None for a dry run and empty for a verified apply.

    Raises:
        ValueError: If InfluxDB rejects a write, or the audit still finds a gap.
    """
    if not settings.apply:
        return ([], None)
    if not points:
        return ([], [])
    statuses = write_points(
        settings.influx_url,
        token,
        settings.org,
        settings.bucket,
        points,
        settings.batch_lines,
        group_by_day=settings.group_writes_by_day,
    )
    remaining_after_write = _fleet_reconciliation.missing_planned_points(
        points,
        _fleet_reconciliation.read_fleet_payload_presence(
            settings, token, start_ms=start_ms, end_ms=end_ms
        ),
    )
    if remaining_after_write:
        raise ValueError(
            "post-write Influx identity audit still finds "
            f"{len(remaining_after_write)} missing payload points"
        )
    return (statuses, remaining_after_write)


def _build_fleet_backfill_report(
    settings: FleetBackfillSettings,
    plan: _BackfillPlan,
    *,
    start_ms: int,
    end_ms: int,
    statuses: Sequence[int],
    remaining_after_write: Sequence[PlannedPoint] | None,
) -> dict[str, Any]:
    """Build the credential-free report from the execution plan and verified outcome.

    Args:
        settings: Execution settings recorded as non-secret report policy.
        plan: Exact source plan used for writes and verification.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive source upper bound.
        statuses: Successful InfluxDB write HTTP statuses.
        remaining_after_write: Missing planned points after verification, or None for dry runs.

    Returns:
        Versioned report safe to persist without credential redaction.
    """
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": settings.apply,
        "replay_existing": settings.replay_existing,
        "group_writes_by_day": settings.group_writes_by_day,
        "bucket": settings.bucket,
        "window_start": format_unix_timestamp_ms(start_ms),
        "window_end": format_unix_timestamp_ms(end_ms),
        "timestamp_policy": (
            "Use exact Influx event timestamp for a matched frame counter; otherwise use "
            "the retained ThingsBoard timestamp unchanged."
        ),
        "target_count": len(plan.targets),
        "matched_source_count": len(plan.source_matches),
        "missing_thingsboard_sources": list(plan.missing_sources),
        "full_history_devices": sorted(_fleet_reconciliation.FULL_HISTORY_DEVICES),
        "planned_point_count": len(plan.points),
        "planned_measurements": _sorted_string_counts(
            (point.measurement for point in plan.points)
        ),
        "written_point_count": len(plan.points) if settings.apply else 0,
        "write_batch_count": len(statuses),
        "write_http_statuses": sorted(set(statuses)),
        "post_write_remaining_point_count": len(remaining_after_write)
        if remaining_after_write is not None
        else None,
        "devices": [dict(report) for report in plan.device_reports],
        "excluded": {
            "device_uplink": (
                "ThingsBoard does not retain the canonical per-packet frequency tag."
            ),
            "device_status": "Not sensor payload data and does not share frame counters.",
        },
        "token_in_report": False,
    }


__all__ = ["execute_fleet_backfill"]
