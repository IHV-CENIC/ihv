"""Execute and verify the live ThingsBoard-to-Influx fleet backfill.

The package command owns arguments, credential lookup, report persistence, and diagnostics.
This module owns only the effectful fleet orchestration: source discovery, database lifetime,
optional writes, and identity verification.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb import fleet_backfill_reconciliation as _fleet_reconciliation
from dashboard.influxdb import fleet_backfill_source_planning as _source_planning
from dashboard.influxdb.fleet_backfill_contracts import validated_backfill_window
from dashboard.influxdb.fleet_backfill_influx import write_points
from dashboard.influxdb.fleet_backfill_planning import PlannedPoint
from dashboard.influxdb.fleet_backfill_reporting import build_fleet_backfill_report
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_thingsboard_devices,
    telemetry_key_ids,
)

if TYPE_CHECKING:
    from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings


def execute_fleet_backfill(
    settings: FleetBackfillSettings,
    token: str,
    tb_password: str,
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
        targets = discover_chirpstack_targets(load_settings(settings.chirpstack_env))
        if settings.device_names:
            requested = set(settings.device_names)
            targets = [target for target in targets if target.device_name in requested]
            selected = {target.device_name for target in targets}
            if selected != requested:
                raise ValueError(
                    "ChirpStack inventory has no selected devices: "
                    f"{sorted(requested - selected)}"
                )
        source_matches, missing_sources = match_sources(
            targets,
            read_thingsboard_devices(connection),
        )
        current_telemetry_key_ids = telemetry_key_ids(connection)
        frames = _fleet_reconciliation.read_fleet_frame_times(
            settings,
            token,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        presence = _fleet_reconciliation.read_fleet_payload_presence(
            settings,
            token,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        points, device_reports = _source_planning.plan_source_points(
            connection,
            targets=targets,
            source_matches=source_matches,
            telemetry_keys=current_telemetry_key_ids,
            start_ms=start_ms,
            end_ms=end_ms,
            frames=frames,
            presence=set() if settings.replay_existing else presence,
        )
    finally:
        connection.close()

    statuses: list[int] = []
    remaining_after_write: list[PlannedPoint] | None = [] if settings.apply else None
    if settings.apply and points:
        statuses = write_points(
            settings.influx_url,
            token,
            settings.org,
            settings.bucket,
            points,
            settings.batch_lines,
            group_by_day=settings.group_writes_by_day,
        )
        post_write_presence = _fleet_reconciliation.read_fleet_payload_presence(
            settings,
            token,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        remaining_after_write = _fleet_reconciliation.missing_planned_points(
            points,
            post_write_presence,
        )
        if remaining_after_write:
            raise ValueError(
                "post-write Influx identity audit still finds "
                f"{len(remaining_after_write)} missing payload points"
            )
    return build_fleet_backfill_report(
        settings,
        start_ms=start_ms,
        end_ms=end_ms,
        targets=targets,
        source_matches=source_matches,
        missing_sources=missing_sources,
        points=points,
        device_reports=device_reports,
        statuses=statuses,
        remaining_after_write=remaining_after_write,
        full_history_devices=_fleet_reconciliation.FULL_HISTORY_DEVICES,
    )


__all__ = ["execute_fleet_backfill"]
