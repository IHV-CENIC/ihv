"""Build auditable ATMOS GDD telemetry with KSTS filling true temperature gaps."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from dashboard.thingsboard.thingsboard_api import ThingsBoardSession, session_request
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY as _KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY as _KSTS_DAILY_GDD_KEY,
)


ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
KSTS_DEVICE_ID = "30ce38f0-8b72-11f1-8f07-39f8212df08f"
AIR_TEMPERATURE_KEY = "airTemperature"
DAILY_GDD_KEY = "dailyGddKstsGapFilled"
CUMULATIVE_GDD_KEY = "cumulativeGddKstsGapFilled"
MEAN_TEMPERATURE_KEY = "gddDailyMeanTemperature"
TEMPERATURE_SOURCE_KEY = "gddTemperatureSource"
ATMOS_SOURCE = "ATMOS41"
KSTS_SOURCE = "KSTS"
BASE_TEMPERATURE_C = 10.0
TIMEZONE = ZoneInfo("America/Los_Angeles")


def iter_dates(start_date: date, end_date: date) -> Iterable[date]:
    """Yield inclusive calendar dates in ascending order."""

    if start_date > end_date:
        raise ValueError("start_date must not be after end_date")
    current = start_date
    while current <= end_date:
        yield current
        current += timedelta(days=1)


def local_day_bounds(day: date) -> tuple[int, int]:
    """Return the inclusive Unix-millisecond bounds for one vineyard-local day."""

    start = datetime.combine(day, time.min, tzinfo=TIMEZONE)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=TIMEZONE)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000) - 1


def daily_average_path(device_id: str, day: date) -> str:
    """Build one precise local-day AVG request for an air-temperature series."""

    start_ts, end_ts = local_day_bounds(day)
    query = urlencode(
        {
            "keys": AIR_TEMPERATURE_KEY,
            "startTs": start_ts,
            "endTs": end_ts,
            "interval": end_ts - start_ts + 1,
            "limit": 1,
            "agg": "AVG",
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{query}"


def parse_daily_average(payload: object) -> float | None:
    """Normalize one ThingsBoard aggregate payload into a finite temperature."""

    if not isinstance(payload, Mapping):
        return None
    rows = payload.get(AIR_TEMPERATURE_KEY)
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
    session: ThingsBoardSession,
    *,
    device_id: str,
    day: date,
) -> float | None:
    """Fetch one device's daily mean temperature for a vineyard-local day."""

    payload = session_request(
        session,
        path=daily_average_path(device_id, day),
        method="GET",
    )
    return parse_daily_average(payload)


def telemetry_timestamp(day: date) -> int:
    """Use a stable local-noon timestamp for one derived daily record."""

    local_noon = datetime.combine(day, time(hour=12, minute=2), tzinfo=TIMEZONE)
    return int(local_noon.timestamp() * 1000)


def build_hybrid_records(
    temperatures: Iterable[tuple[date, float | None, float | None]],
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Prefer ATMOS daily means, fill gaps from KSTS, and accumulate base-50 GDD."""

    records: list[dict[str, Any]] = []
    ksts_filled_dates: list[str] = []
    unresolved_dates: list[str] = []
    cumulative_gdd = 0.0
    for day, atmos_temperature, ksts_temperature in temperatures:
        if atmos_temperature is not None and math.isfinite(atmos_temperature):
            temperature = atmos_temperature
            source = ATMOS_SOURCE
        elif ksts_temperature is not None and math.isfinite(ksts_temperature):
            temperature = ksts_temperature
            source = KSTS_SOURCE
            ksts_filled_dates.append(day.isoformat())
        else:
            unresolved_dates.append(day.isoformat())
            continue

        daily_gdd = max(0.0, temperature - BASE_TEMPERATURE_C) * 1.8
        cumulative_gdd += daily_gdd
        records.append(
            {
                "ts": telemetry_timestamp(day),
                "values": {
                    DAILY_GDD_KEY: round(daily_gdd, 5),
                    CUMULATIVE_GDD_KEY: round(cumulative_gdd, 5),
                    MEAN_TEMPERATURE_KEY: round(temperature, 5),
                    TEMPERATURE_SOURCE_KEY: source,
                },
            }
        )
    return records, ksts_filled_dates, unresolved_dates


def build_ksts_gdd_records(
    temperatures: Iterable[tuple[date, float | None]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Build a KSTS-only cumulative series through its last contiguous day."""

    records: list[dict[str, Any]] = []
    unresolved_dates: list[str] = []
    cumulative_gdd = 0.0
    series_complete = True
    for day, temperature in temperatures:
        if temperature is None or not math.isfinite(temperature):
            unresolved_dates.append(day.isoformat())
            series_complete = False
            continue
        if not series_complete:
            continue
        daily_gdd = max(0.0, temperature - BASE_TEMPERATURE_C) * 1.8
        cumulative_gdd += daily_gdd
        records.append(
            {
                "ts": telemetry_timestamp(day),
                "values": {
                    _KSTS_DAILY_GDD_KEY: round(daily_gdd, 5),
                    _KSTS_CUMULATIVE_GDD_KEY: round(cumulative_gdd, 5),
                },
            }
        )
    return records, unresolved_dates


def collect_hybrid_temperatures(
    session: ThingsBoardSession,
    *,
    start_date: date,
    end_date: date,
    fetch_average: Callable[..., float | None] = fetch_daily_average,
) -> list[tuple[date, float | None, float | None]]:
    """Collect independent ATMOS and KSTS daily means for comparison."""

    temperatures: list[tuple[date, float | None, float | None]] = []
    for day in iter_dates(start_date, end_date):
        atmos_temperature = fetch_average(
            session,
            device_id=ATMOS41_DEVICE_ID,
            day=day,
        )
        ksts_temperature = fetch_average(
            session,
            device_id=KSTS_DEVICE_ID,
            day=day,
        )
        temperatures.append((day, atmos_temperature, ksts_temperature))
    return temperatures


__all__ = [
    "AIR_TEMPERATURE_KEY",
    "ATMOS41_DEVICE_ID",
    "ATMOS_SOURCE",
    "BASE_TEMPERATURE_C",
    "CUMULATIVE_GDD_KEY",
    "DAILY_GDD_KEY",
    "KSTS_DEVICE_ID",
    "KSTS_SOURCE",
    "MEAN_TEMPERATURE_KEY",
    "TEMPERATURE_SOURCE_KEY",
    "build_hybrid_records",
    "build_ksts_gdd_records",
    "collect_hybrid_temperatures",
    "daily_average_path",
    "fetch_daily_average",
    "iter_dates",
    "local_day_bounds",
    "parse_daily_average",
    "telemetry_timestamp",
]
