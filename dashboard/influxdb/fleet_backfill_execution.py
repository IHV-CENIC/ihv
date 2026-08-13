"""Execute and verify the live ThingsBoard-to-Influx fleet backfill.

The package command owns arguments, credential lookup, report persistence, and diagnostics.
This module owns the effectful fleet workflow: source discovery, bounded live reads,
timestamp-safe point planning, optional writes, identity verification, and report assembly.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import psycopg2

from dashboard.chirpstack.client import load_settings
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
    parse_timestamp,
    plan_missing_points,
)
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_telemetry_rows,
    read_thingsboard_devices,
    telemetry_key_ids,
)


_FULL_HISTORY_DEVICES = frozenset({"EM300-DI"})


@dataclass(frozen=True)
class FleetBackfillSettings:
    """Configure one fleet-wide missing-payload backfill execution.

    Attributes:
        chirpstack_env: Environment file used for authenticated ChirpStack discovery.
        influx_url: InfluxDB API base URL.
        org: InfluxDB organization name.
        bucket: InfluxDB bucket containing canonical device measurements.
        tb_host: ThingsBoard PostgreSQL host.
        tb_port: ThingsBoard PostgreSQL port.
        tb_db: ThingsBoard PostgreSQL database name.
        tb_user: ThingsBoard PostgreSQL user.
        start: Inclusive RFC 3339 lower bound for ordinary fleet sources.
        end: Inclusive RFC 3339 upper bound for every source.
        batch_lines: Maximum line-protocol points written per request.
        apply: Whether planned points may be written.
        replay_existing: Whether to plan every source point for idempotent replica reseeding.
    """

    chirpstack_env: Path
    influx_url: str
    org: str
    bucket: str
    tb_host: str
    tb_port: int
    tb_db: str
    tb_user: str
    start: str
    end: str
    batch_lines: int
    apply: bool
    replay_existing: bool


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

    start_ms, end_ms = _validated_window(settings)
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
    return _backfill_report(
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
    )


def _validated_window(settings: FleetBackfillSettings) -> tuple[int, int]:
    """Return the validated execution window in Unix milliseconds.

    Args:
        settings: Backfill settings containing RFC 3339 bounds and mutation mode.

    Returns:
        Inclusive start and end timestamps in Unix milliseconds.

    Raises:
        ValueError: If the end does not follow the start or replay mode is not applied.
    """

    start_ms = parse_timestamp(settings.start)
    end_ms = parse_timestamp(settings.end)
    if end_ms <= start_ms:
        raise ValueError("end must be after start")
    if settings.replay_existing and not settings.apply:
        raise ValueError("--replay-existing requires --apply")
    return start_ms, end_ms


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
                "planned_measurements": _measurement_counts(points),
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


def _measurement_counts(points: Sequence[PlannedPoint]) -> dict[str, int]:
    """Count planned points by canonical Influx measurement.

    Args:
        points: Planned fleet payload points.

    Returns:
        Lexically ordered measurement counts.
    """

    return dict(sorted(Counter(point.measurement for point in points).items()))


def _backfill_report(
    settings: FleetBackfillSettings,
    *,
    start_ms: int,
    end_ms: int,
    targets: Sequence[ChirpStackTarget],
    source_matches: Mapping[ChirpStackTarget, str],
    missing_sources: Sequence[str],
    points: Sequence[PlannedPoint],
    device_reports: Sequence[Mapping[str, Any]],
    statuses: Sequence[int],
    remaining_after_write: Sequence[PlannedPoint] | None,
) -> dict[str, Any]:
    """Build the stable credential-free fleet backfill report.

    Args:
        settings: Execution settings recorded as non-secret report policy.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.
        targets: Complete discovered ChirpStack fleet.
        source_matches: Matched target-to-ThingsBoard entity identities.
        missing_sources: Canonical device names without a ThingsBoard source.
        points: Planned payload points.
        device_reports: Per-device source and plan statistics.
        statuses: Successful InfluxDB write HTTP statuses.
        remaining_after_write: Missing points after applied verification, or ``None`` for
            dry-run.

    Returns:
        Versioned report safe to persist without credential redaction.
    """

    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "apply": settings.apply,
        "replay_existing": settings.replay_existing,
        "bucket": settings.bucket,
        "window_start": flux_timestamp(start_ms),
        "window_end": flux_timestamp(end_ms),
        "timestamp_policy": (
            "Use exact Influx event timestamp for a matched frame counter; otherwise use "
            "the retained ThingsBoard timestamp unchanged."
        ),
        "target_count": len(targets),
        "matched_source_count": len(source_matches),
        "missing_thingsboard_sources": list(missing_sources),
        "full_history_devices": sorted(_FULL_HISTORY_DEVICES),
        "planned_point_count": len(points),
        "planned_measurements": _measurement_counts(points),
        "written_point_count": len(points) if settings.apply else 0,
        "write_batch_count": len(statuses),
        "write_http_statuses": sorted(set(statuses)),
        "post_write_remaining_point_count": (
            len(remaining_after_write) if remaining_after_write is not None else None
        ),
        "devices": [dict(report) for report in device_reports],
        "excluded": {
            "device_uplink": (
                "ThingsBoard does not retain the canonical per-packet frequency tag."
            ),
            "device_status": "Not sensor payload data and does not share frame counters.",
        },
        "token_in_report": False,
    }


__all__ = ["FleetBackfillSettings", "execute_fleet_backfill"]
