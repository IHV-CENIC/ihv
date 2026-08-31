"""Plan fleet backfill points from matched ThingsBoard sources."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from dashboard.influxdb import fleet_backfill_reconciliation as _fleet_reconciliation
from dashboard.influxdb.fleet_backfill_packets import ChirpStackTarget, build_packets
from dashboard.influxdb.fleet_backfill_planning import (
    PlannedPoint,
    plan_missing_points,
)
from dashboard.influxdb.fleet_backfill_sources import read_telemetry_rows
from scripts.summary_values import sorted_string_counts as _sorted_string_counts
from scripts.time_helpers import format_unix_timestamp_ms


def plan_source_points(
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
                "source_start": format_unix_timestamp_ms(source_start),
                "planned_measurements": _sorted_string_counts(
                    point.measurement for point in points
                ),
                **source_stats,
                **plan_stats,
            }
        )
    return all_points, device_reports


__all__ = ["plan_source_points"]
