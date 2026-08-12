"""Collect source daily means and verify materialized block GDD telemetry."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any
from urllib.error import HTTPError

from dashboard.thingsboard.block_gdd_materialization import BlockGddPlan
from dashboard.thingsboard.block_gdd_sources import (
    BlockGddSources,
    TemperatureDevice,
)
from dashboard.thingsboard.hybrid_gdd_backfill import (
    AIR_TEMPERATURE_KEY,
    KSTS_DEVICE_ID,
    TIMEZONE,
    iter_dates,
    local_day_bounds,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    DAILY_TIMESTAMP_HOUR,
    DAILY_TIMESTAMP_MINUTE,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_timeseries,
    fetch_timeseries_rows,
)


MAX_WINDOW_DAYS = 14
SOURCE_READ_LIMIT_PER_KEY = 3_000
DERIVED_READ_LIMIT_PER_KEY = 2_000
MAX_SOURCE_WORKERS = 8


def _finite_value(raw_value: object) -> float | None:
    """Normalize one ThingsBoard value into a finite float."""

    if isinstance(raw_value, bool):
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def daily_means_from_rows(
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    start_date: date,
    end_date: date,
) -> dict[str, dict[date, float]]:
    """Average finite raw telemetry into exact vineyard-local calendar days."""

    values: dict[str, dict[date, list[float]]] = defaultdict(lambda: defaultdict(list))
    for key, rows in rows_by_key.items():
        for row in rows:
            timestamp = row.get("ts")
            if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
                continue
            day = datetime.fromtimestamp(timestamp / 1000, tz=TIMEZONE).date()
            value = _finite_value(row.get("value"))
            if start_date <= day <= end_date and value is not None:
                values[key][day].append(value)
    return {
        key: {day: sum(day_values) / len(day_values) for day, day_values in by_day.items()}
        for key, by_day in values.items()
    }


def ksts_daily_means_from_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    start_date: date,
    end_date: date,
) -> dict[date, float]:
    """Prefer NOAA daily summaries and otherwise average current hourly KSTS rows."""

    by_day: dict[date, list[float]] = defaultdict(list)
    daily_archive: dict[date, list[float]] = defaultdict(list)
    for row in rows:
        timestamp = row.get("ts")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            continue
        local = datetime.fromtimestamp(timestamp / 1000, tz=TIMEZONE)
        day = local.date()
        value = _finite_value(row.get("value"))
        if not start_date <= day <= end_date or value is None:
            continue
        by_day[day].append(value)
        if (local.hour, local.minute) == (
            DAILY_TIMESTAMP_HOUR,
            DAILY_TIMESTAMP_MINUTE,
        ):
            daily_archive[day].append(value)
    return {
        day: sum(daily_archive.get(day, values)) / len(daily_archive.get(day, values))
        for day, values in by_day.items()
    }


def fetch_device_daily_means(
    session: ThingsBoardSession,
    *,
    device: TemperatureDevice,
    start_date: date,
    end_date: date,
    fetch_average: Callable[..., object] = fetch_timeseries,
) -> dict[str, dict[date, float]]:
    """Fetch exact local-day server averages for one source device."""

    daily_means: dict[str, dict[date, float]] = defaultdict(dict)
    for day in iter_dates(start_date, end_date):
        start_ts, end_ts = local_day_bounds(day)
        try:
            payload = fetch_average(
                session,
                device_id=device.device_id,
                keys=device.keys,
                start_ts=start_ts,
                end_ts=end_ts,
                interval_ms=end_ts - start_ts + 1,
                limit=1,
                aggregation="AVG",
            )
        except HTTPError as error:
            raise RuntimeError(
                f"ThingsBoard source read failed for {device.device_name} "
                f"on {day}: HTTP {error.code}"
            ) from error
        if not isinstance(payload, Mapping):
            raise ValueError(
                f"ThingsBoard daily average for {device.device_name} on {day} is not an object"
            )
        for key in device.keys:
            rows = payload.get(key)
            if not isinstance(rows, list) or not rows or not isinstance(rows[0], Mapping):
                continue
            value = _finite_value(rows[0].get("value"))
            if value is not None:
                daily_means[key][day] = value
    return dict(daily_means)


def collect_daily_means(
    session: ThingsBoardSession,
    *,
    sources: Sequence[BlockGddSources],
    start_date: date,
    end_date: date,
) -> tuple[dict[str, dict[str, dict[date, float]]], dict[date, float]]:
    """Collect every unique block source plus the independent KSTS fallback."""

    devices = {
        device.device_id: device
        for block in sources
        for device in (
            block.upslope,
            block.downslope,
            block.upslope_soil,
            block.downslope_soil,
        )
    }
    daily_means: dict[str, dict[str, dict[date, float]]] = {}
    with ThreadPoolExecutor(max_workers=MAX_SOURCE_WORKERS) as executor:
        futures = {
            device_id: executor.submit(
                fetch_device_daily_means,
                session,
                device=device,
                start_date=start_date,
                end_date=end_date,
            )
            for device_id, device in sorted(devices.items())
        }
        for device_id, future in futures.items():
            daily_means[device_id] = future.result()
    ksts_device = TemperatureDevice(
        device_id=KSTS_DEVICE_ID,
        device_name="NWS KSTS Reference",
        keys=(AIR_TEMPERATURE_KEY,),
    )
    ksts_rows: list[dict[str, Any]] = []
    window_start = start_date
    while window_start <= end_date:
        window_end = min(
            window_start + timedelta(days=MAX_WINDOW_DAYS - 1),
            end_date,
        )
        start_ts, _ = local_day_bounds(window_start)
        _, end_ts = local_day_bounds(window_end)
        rows = fetch_timeseries_rows(
            session,
            device_id=ksts_device.device_id,
            keys=ksts_device.keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=SOURCE_READ_LIMIT_PER_KEY,
        )
        ksts_rows.extend(rows.get(AIR_TEMPERATURE_KEY, []))
        window_start = window_end + timedelta(days=1)
    return daily_means, ksts_daily_means_from_rows(
        ksts_rows,
        start_date=start_date,
        end_date=end_date,
    )


def verify_plan_readback(
    session: ThingsBoardSession,
    *,
    plan: BlockGddPlan,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Return exact key/timestamp mismatches after an applied materialization."""

    start_ts, _ = local_day_bounds(start_date)
    _, end_ts = local_day_bounds(end_date)
    mismatches: list[dict[str, Any]] = []
    for device_id, records in plan.records_by_device.items():
        expected = {
            (key, record["ts"]): value
            for record in records
            for key, value in record["values"].items()
        }
        keys = sorted({key for key, _timestamp in expected})
        actual_rows = fetch_timeseries_rows(
            session,
            device_id=device_id,
            keys=keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=DERIVED_READ_LIMIT_PER_KEY,
        )
        actual = {
            (key, row.get("ts")): row.get("value")
            for key, rows in actual_rows.items()
            for row in rows
        }
        for identity, expected_value in expected.items():
            actual_value = actual.get(identity)
            matches = (
                str(actual_value) == expected_value
                if isinstance(expected_value, str)
                else _finite_value(actual_value) == float(expected_value)
            )
            if not matches:
                mismatches.append(
                    {
                        "deviceId": device_id,
                        "key": identity[0],
                        "ts": identity[1],
                        "expected": expected_value,
                        "actual": actual_value,
                    }
                )
    return mismatches


__all__ = [
    "collect_daily_means",
    "daily_means_from_rows",
    "fetch_device_daily_means",
    "ksts_daily_means_from_rows",
    "verify_plan_readback",
]
