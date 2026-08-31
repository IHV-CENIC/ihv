"""Assemble credential-free ThingsBoard-to-Influx fleet-backfill reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from dashboard.influxdb.fleet_backfill_planning import PlannedPoint
from scripts.time_helpers import format_unix_timestamp_ms, utc_now_iso

if TYPE_CHECKING:
    from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings
    from dashboard.influxdb.fleet_backfill_packets import ChirpStackTarget


def measurement_counts(points: Sequence[PlannedPoint]) -> dict[str, int]:
    """Count planned points by canonical Influx measurement.

    Args:
        points: Planned fleet payload points.

    Returns:
        Lexically ordered measurement counts.
    """

    return dict(sorted(Counter(point.measurement for point in points).items()))


def build_fleet_backfill_report(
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
    full_history_devices: Collection[str],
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
        full_history_devices: Devices whose retained sources are read from the Unix epoch.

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
        "target_count": len(targets),
        "matched_source_count": len(source_matches),
        "missing_thingsboard_sources": list(missing_sources),
        "full_history_devices": sorted(full_history_devices),
        "planned_point_count": len(points),
        "planned_measurements": measurement_counts(points),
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


__all__ = ["build_fleet_backfill_report", "measurement_counts"]
