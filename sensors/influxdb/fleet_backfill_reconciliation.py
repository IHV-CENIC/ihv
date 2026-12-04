"""Read and reconcile fleet-specific Influx backfill identities.

Frame-time and payload-presence reads share ordinary and selected-device read selection here
while retaining separate result aggregation and identity contracts.
"""

from __future__ import annotations

from collections.abc import Sequence

from sensors.influxdb.fleet_backfill_contracts import FleetBackfillSettings
from sensors.influxdb.fleet_backfill_influx import (
    frame_times,
    merge_frame_times,
    payload_presence,
)
from sensors.influxdb.fleet_backfill_planning import PlannedPoint


def read_fleet_frame_times(
    settings: FleetBackfillSettings,
    token: str,
    *,
    start_ms: int,
    end_ms: int,
) -> dict[tuple[str, int], list[int]]:
    """Read frame timestamps for the ordinary or selected-device windows.

    Args:
        settings: Influx endpoint, organization, and bucket settings.
        token: InfluxDB query token.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.

    Returns:
        Counter-reset-aware frame timestamps keyed by device and frame counter.
    """

    frames: dict[tuple[str, int], list[int]] = {}
    for device_name in _influx_read_device_names(settings):
        merge_frame_times(
            frames,
            frame_times(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                start_ms,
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
    """Read payload identities for the ordinary or selected-device windows.

    Args:
        settings: Influx endpoint, organization, and bucket settings.
        token: InfluxDB query token.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound.

    Returns:
        Existing device, measurement, and nanosecond timestamp identities.
    """

    presence: set[tuple[str, str, int]] = set()
    for device_name in _influx_read_device_names(settings):
        presence.update(
            payload_presence(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                start_ms,
                end_ms,
                device_name=device_name,
            )
        )
    return presence


def _influx_read_device_names(settings: FleetBackfillSettings) -> tuple[str | None, ...]:
    """Return the device filter for each Influx read in one fleet reconciliation.

    Args:
        settings: Fleet settings containing an optional exact device subset.

    Returns:
        One name for each selected device. An unbounded fleet read returns ``(None,)`` for one
        all-device read.
    """

    return settings.device_names or (None,)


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
    "missing_planned_points",
    "read_fleet_frame_times",
    "read_fleet_payload_presence",
]
