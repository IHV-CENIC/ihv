"""Read and reconcile fleet-specific Influx backfill identities.

Frame-time and payload-presence reads share ordinary, selected-device, and forced full-history
window selection here while retaining separate result aggregation and identity contracts.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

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
    for device_name, selected_start_ms, selected_end_ms in _fleet_history_windows(
        settings,
        start_ms=start_ms,
        end_ms=end_ms,
    ):
        merge_frame_times(
            frames,
            frame_times(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                selected_start_ms,
                selected_end_ms,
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
    for device_name, selected_start_ms, selected_end_ms in _fleet_history_windows(
        settings,
        start_ms=start_ms,
        end_ms=end_ms,
    ):
        presence.update(
            payload_presence(
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                selected_start_ms,
                selected_end_ms,
                device_name=device_name,
            )
        )
    return presence


def _fleet_history_windows(
    settings: FleetBackfillSettings,
    *,
    start_ms: int,
    end_ms: int,
) -> Iterator[tuple[str | None, int, int]]:
    """Yield each Influx history window required by one fleet reconciliation.

    Args:
        settings: Fleet settings containing an optional exact device subset.
        start_ms: Inclusive ordinary fleet lower bound.
        end_ms: Inclusive upper bound for every read.

    Yields:
        Device name, selected lower bound, and common upper bound. Unbounded fleet reads first
        cover the ordinary all-device window and then force full history for exceptional
        devices; explicitly selected exceptional devices use full history directly.
    """

    for device_name in settings.device_names or (None,):
        selected_start_ms = 0 if device_name in FULL_HISTORY_DEVICES else start_ms
        yield device_name, selected_start_ms, end_ms
    if not settings.device_names:
        for device_name in FULL_HISTORY_DEVICES:
            yield device_name, 0, end_ms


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
