"""Read daily ATMOS and KSTS temperatures for hybrid GDD materialization.

This effectful owner adapts finite ThingsBoard aggregates and collects the two source series.
Vineyard calendar policy and pure record construction belong to their direct sibling owners.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from datetime import date

from dashboard.thingsboard.gdd_daily_contract import (
    AIR_TEMPERATURE_KEY as _AIR_TEMPERATURE_KEY,
    ATMOS41_DEVICE_ID as _ATMOS41_DEVICE_ID,
    KSTS_DEVICE_ID as _KSTS_DEVICE_ID,
    iter_dates as _iter_dates,
    local_day_bounds as _local_day_bounds,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_timeseries as _fetch_timeseries,
)


def parse_daily_average(payload: object) -> float | None:
    """Normalize one ThingsBoard aggregate payload into a finite temperature.

    Args:
        payload: Decoded ThingsBoard response for the air-temperature aggregation.

    Returns:
        The finite aggregate temperature, or ``None`` for a missing or malformed value.
    """

    if not isinstance(payload, Mapping):
        return None
    rows = payload.get(_AIR_TEMPERATURE_KEY)
    if not isinstance(rows, list) or not rows:
        return None
    row = rows[0]
    if not isinstance(row, Mapping):
        return None
    try:
        value = float(row.get("value"))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def fetch_daily_average(
    session: _ThingsBoardSession,
    *,
    device_id: str,
    day: date,
) -> float | None:
    """Fetch one device's daily mean temperature for a vineyard-local day.

    Args:
        session: Authenticated ThingsBoard session.
        device_id: Source device identifier.
        day: Vineyard-local date to aggregate.

    Returns:
        The finite daily mean, or ``None`` when ThingsBoard has no usable aggregate.
    """

    start_ts, end_ts = _local_day_bounds(day)
    payload = _fetch_timeseries(
        session,
        device_id=device_id,
        keys=(_AIR_TEMPERATURE_KEY,),
        start_ts=start_ts,
        end_ts=end_ts,
        interval_ms=end_ts - start_ts + 1,
        limit=1,
        aggregation="AVG",
    )
    return parse_daily_average(payload)


def collect_hybrid_temperatures(
    session: _ThingsBoardSession,
    *,
    start_date: date,
    end_date: date,
    fetch_average: Callable[..., float | None] = fetch_daily_average,
) -> list[tuple[date, float | None, float | None]]:
    """Collect independent ATMOS and KSTS daily means for comparison.

    Args:
        session: Authenticated ThingsBoard session.
        start_date: First vineyard-local date to query.
        end_date: Final vineyard-local date to query.
        fetch_average: Injectable daily aggregation reader.

    Returns:
        Date, ATMOS mean, and KSTS mean tuples in ascending date order.

    Raises:
        ValueError: If ``start_date`` follows ``end_date``.
    """

    temperatures: list[tuple[date, float | None, float | None]] = []
    for day in _iter_dates(start_date, end_date):
        atmos_temperature = fetch_average(
            session,
            device_id=_ATMOS41_DEVICE_ID,
            day=day,
        )
        ksts_temperature = fetch_average(
            session,
            device_id=_KSTS_DEVICE_ID,
            day=day,
        )
        temperatures.append((day, atmos_temperature, ksts_temperature))
    return temperatures


__all__ = [
    "collect_hybrid_temperatures",
    "fetch_daily_average",
    "parse_daily_average",
]
