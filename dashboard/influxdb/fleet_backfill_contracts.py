"""Define immutable fleet-backfill settings and execution-admission policy."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dashboard.influxdb.fleet_backfill_planning import parse_timestamp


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
        device_names: Optional exact device-name subset for bounded recovery.
        group_writes_by_day: Whether write batches are isolated by measurement and UTC day.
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
    device_names: tuple[str, ...] = ()
    group_writes_by_day: bool = True


def validated_backfill_window(settings: FleetBackfillSettings) -> tuple[int, int]:
    """Return the admitted execution window in Unix milliseconds.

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


__all__ = ["FleetBackfillSettings", "validated_backfill_window"]
