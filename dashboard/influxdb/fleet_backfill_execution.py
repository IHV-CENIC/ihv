"""Execute and verify the live ThingsBoard-to-Influx fleet backfill.

The package command owns arguments, credential lookup, report persistence, and diagnostics.
This module owns only the effectful fleet workflow: source discovery, bounded live reads,
timestamp-safe point planning, optional writes, and identity verification.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, Sequence

import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.fleet_backfill_contracts import validated_backfill_window
from dashboard.influxdb.fleet_backfill_influx import (
    frame_times,
    merge_frame_times,
    payload_presence,
    write_points,
)
from dashboard.influxdb.fleet_backfill_packets import ChirpStackTarget, build_packets
from dashboard.influxdb.fleet_backfill_planning import (
    PlannedPoint,
    flux_timestamp,
    plan_missing_points,
)
from dashboard.influxdb.fleet_backfill_reporting import (
    build_fleet_backfill_report,
    measurement_counts,
)
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_telemetry_rows,
    read_thingsboard_devices,
    telemetry_key_ids,
)

if TYPE_CHECKING:
    from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings


_FULL_HISTORY_DEVICES = frozenset({"EM300-DI"})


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
        source_matches, missing_sources = match_sources(
            targets,
            read_thingsboard_devices(connection),
        )
        current_telemetry_key_ids = telemetry_key_ids(connection)
        frames = _fleet_frame_times(settings, token, start_ms=start_ms, end_ms=end_ms)
        presence = _fleet_payload_presence(settings, token, start_ms=start_ms, end_ms=end_ms)
        points, device_reports = _plan_source_points(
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
        )
        post_write_presence = _fleet_payload_presence(
            settings,
            token,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        remaining_after_write = _missing_planned_points(points, post_write_presence)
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
        full_history_devices=_FULL_HISTORY_DEVICES,
    )


def _fleet_frame_times(
    settings: FleetBackfillSettings,
    token: str,
    *,
    start_ms: int,
    end_ms: int,
) -> dict[tuple[str, int], list[int]]:
    """Read ordinary-window and required full-history frame timestamps.

    Args:
        settings: Influx endpoint, organization, and bucket settings.
        token: InfluxDB query token.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.

    Returns:
        Counter-reset-aware frame timestamps keyed by device and frame counter.
    """

    frames = frame_times(
        settings.influx_url,
        token,
        settings.org,
        settings.bucket,
        start_ms,
        end_ms,
    )
    for device_name in _FULL_HISTORY_DEVICES:
        merge_frame_times(
            frames,
            frame_times(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                0,
                end_ms,
                device_name=device_name,
            ),
        )
    return frames


def _fleet_payload_presence(
    settings: FleetBackfillSettings,
    token: str,
    *,
    start_ms: int,
    end_ms: int,
) -> set[tuple[str, str, int]]:
    """Read ordinary-window and required full-history payload identities.

    Args:
        settings: Influx endpoint, organization, and bucket settings.
        token: InfluxDB query token.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.

    Returns:
        Existing device, measurement, and nanosecond timestamp identities.
    """

    presence = payload_presence(
        settings.influx_url,
        token,
        settings.org,
        settings.bucket,
        start_ms,
        end_ms,
    )
    for device_name in _FULL_HISTORY_DEVICES:
        presence.update(
            payload_presence(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                0,
                end_ms,
                device_name=device_name,
            )
        )
    return presence


def _plan_source_points(
    connection: Any,
    *,
    targets: Sequence[ChirpStackTarget],
    source_matches: Mapping[ChirpStackTarget, str],
    telemetry_keys: Sequence[int],
    start_ms: int,
    end_ms: int,
    frames: Mapping[tuple[str, int], Sequence[int]],
    presence: set[tuple[str, str, int]],
) -> tuple[list[PlannedPoint], list[dict[str, Any]]]:
    """Plan missing points and per-device source reports for matched sources.

    Args:
        connection: Open ThingsBoard PostgreSQL connection.
        targets: Complete discovered ChirpStack fleet in stable order.
        source_matches: Canonical target-to-ThingsBoard entity matches.
        telemetry_keys: ThingsBoard payload and correlation key IDs.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.
        frames: Canonical Influx frame timestamps.
        presence: Existing payload identities, or an empty set for explicit replay.

    Returns:
        Planned points and same-order per-device planning reports.
    """

    all_points: list[PlannedPoint] = []
    device_reports: list[dict[str, Any]] = []
    for target in targets:
        device_id = source_matches.get(target)
        if device_id is None:
            continue
        source_start = 0 if target.device_name in _FULL_HISTORY_DEVICES else start_ms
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
        points, plan_stats = plan_missing_points(
            packets,
            frame_times=frames,
            payload_presence=presence,
        )
        all_points.extend(points)
        device_reports.append(
            {
                "application_name": target.application_name,
                "device_name": target.device_name,
                "dev_eui": target.dev_eui,
                "source_start": flux_timestamp(source_start),
                "planned_measurements": measurement_counts(points),
                **source_stats,
                **plan_stats,
            }
        )
    return all_points, device_reports


def _missing_planned_points(
    points: Sequence[PlannedPoint],
    presence: set[tuple[str, str, int]],
) -> list[PlannedPoint]:
    """Return planned points absent from the post-write identity readback.

    Args:
        points: Points submitted to InfluxDB.
        presence: Payload identities observed after the write.

    Returns:
        Submitted points whose exact device, measurement, and timestamp remain absent.
    """

    return [
        point
        for point in points
        if (point.target.device_name, point.measurement, point.timestamp_ns) not in presence
    ]


__all__ = ["execute_fleet_backfill"]
