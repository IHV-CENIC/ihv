"""Read and reconcile fleet-specific Influx backfill identities."""

from __future__ import annotations

from collections.abc import Sequence

from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings
from dashboard.influxdb.fleet_backfill_influx import (
    frame_times,
    merge_frame_times,
    payload_presence,
)
from dashboard.influxdb.fleet_backfill_planning import PlannedPoint


FULL_HISTORY_DEVICES = frozenset({"EM300-DI"})


def read_fleet_frame_times(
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

    frames: dict[tuple[str, int], list[int]] = {}
    selected_devices = settings.device_names or (None,)
    for device_name in selected_devices:
        selected_start_ms = 0 if device_name in FULL_HISTORY_DEVICES else start_ms
        merge_frame_times(
            frames,
            frame_times(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                selected_start_ms,
                end_ms,
                device_name=device_name,
            ),
        )
    if settings.device_names:
        return frames
    for device_name in FULL_HISTORY_DEVICES:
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


def read_fleet_payload_presence(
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

    presence: set[tuple[str, str, int]] = set()
    selected_devices = settings.device_names or (None,)
    for device_name in selected_devices:
        selected_start_ms = 0 if device_name in FULL_HISTORY_DEVICES else start_ms
        presence.update(
            payload_presence(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                selected_start_ms,
                end_ms,
                device_name=device_name,
            )
        )
    if settings.device_names:
        return presence
    for device_name in FULL_HISTORY_DEVICES:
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


def missing_planned_points(
    points: Sequence[PlannedPoint],
    presence: set[tuple[str, str, int]],
) -> list[PlannedPoint]:
    """Return submitted points absent from an exact post-write identity readback.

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


__all__ = [
    "FULL_HISTORY_DEVICES",
    "missing_planned_points",
    "read_fleet_frame_times",
    "read_fleet_payload_presence",
]
