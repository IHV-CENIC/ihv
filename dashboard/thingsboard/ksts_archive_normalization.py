"""Normalize NOAA KSTS Local Climatological Data into telemetry records.

This module owns pure CSV parsing, unit conversion, daily fallback policy, and telemetry-key
selection. Network retrieval and multi-year source reporting belong to
``ksts_archive_source``.
"""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from statistics import fmean
from typing import Any
from zoneinfo import ZoneInfo


TIMEZONE = "America/Los_Angeles"
DAILY_TIMESTAMP_HOUR = 12
DAILY_TIMESTAMP_MINUTE = 1
AIR_TEMPERATURE_KEY = "airTemperature"
RELATIVE_HUMIDITY_KEY = "relativeHumidity"
DAILY_PRECIPITATION_KEY = "dailyPrecipitation"
PRECIPITATION_TRACE_KEY = "dailyPrecipitationTrace"
KSTS_DAILY_GDD_KEY = "dailyGddBase50F"
KSTS_CUMULATIVE_GDD_KEY = "cumulativeGddBase50F"
BASE_TEMPERATURE_C = 10.0


def _finite_number(raw_value: object) -> float | None:
    """Parse one finite numeric station field.

    Args:
        raw_value: Candidate NOAA CSV field.

    Returns:
        The parsed finite value, or ``None`` for blank, nonnumeric, or non-finite input.
    """

    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    try:
        value = float(raw_value)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _bounded_number(
    raw_value: object,
    *,
    minimum: float,
    maximum: float,
) -> float | None:
    """Parse one finite numeric value inside an inclusive physical bound.

    Args:
        raw_value: Candidate NOAA CSV field.
        minimum: Smallest accepted value.
        maximum: Largest accepted value.

    Returns:
        The bounded value, or ``None`` when parsing or bounds validation fails.
    """

    value = _finite_number(raw_value)
    if value is None or value < minimum or value > maximum:
        return None
    return value


def _daily_timestamp(date_text: str) -> int:
    """Place a daily summary safely inside its local vineyard calendar day.

    Args:
        date_text: ISO-like NOAA date whose first ten characters are ``YYYY-MM-DD``.

    Returns:
        Unix timestamp in milliseconds at the stable local-noon import time.

    Raises:
        ValueError: If the date prefix is not a valid calendar date.
    """

    day = datetime.strptime(date_text[:10], "%Y-%m-%d").replace(
        hour=DAILY_TIMESTAMP_HOUR,
        minute=DAILY_TIMESTAMP_MINUTE,
        tzinfo=ZoneInfo(TIMEZONE),
    )
    return int(day.timestamp() * 1000)


def _hourly_humidity_by_day(rows: Iterable[dict[str, str]]) -> dict[str, float]:
    """Average station humidity by hour, then average equally across each day.

    Args:
        rows: NOAA archive rows containing timestamps and optional hourly humidity.

    Returns:
        Daily humidity means keyed by ISO calendar date.
    """

    by_day_and_hour: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        date_text = row.get("DATE", "")
        humidity = _bounded_number(
            row.get("HourlyRelativeHumidity"),
            minimum=0,
            maximum=100,
        )
        if len(date_text) < 13 or humidity is None:
            continue
        by_day_and_hour[date_text[:10]][date_text[:13]].append(humidity)
    return {
        day: fmean(fmean(values) for values in sorted(hourly.values()))
        for day, hourly in by_day_and_hour.items()
        if hourly
    }


def _temperature_celsius(
    raw_value: object,
    *,
    source_version: str,
) -> float | None:
    """Normalize one dry-bulb temperature to Celsius.

    Args:
        raw_value: Candidate daily or hourly dry-bulb value.
        source_version: NOAA archive generation; ``LCDv1`` values are Fahrenheit.

    Returns:
        A physically bounded Celsius value, or ``None`` for invalid input.
    """

    parsed_value = _finite_number(raw_value)
    if parsed_value is None:
        return None
    value = (parsed_value - 32) * 5 / 9 if source_version == "LCDv1" else parsed_value
    return value if -80 <= value <= 60 else None


def _hourly_temperature_by_day(
    rows: Iterable[dict[str, str]],
    *,
    source_version: str,
) -> dict[str, float]:
    """Average station temperature by hour for missing daily summaries.

    Args:
        rows: NOAA archive rows containing timestamps and optional hourly temperatures.
        source_version: NOAA archive generation used for temperature conversion.

    Returns:
        Daily Celsius means keyed by ISO calendar date.
    """

    by_day_and_hour: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        date_text = row.get("DATE", "")
        temperature = _temperature_celsius(
            row.get("HourlyDryBulbTemperature"),
            source_version=source_version,
        )
        if len(date_text) < 13 or temperature is None:
            continue
        by_day_and_hour[date_text[:10]][date_text[:13]].append(temperature)
    return {
        day: fmean(fmean(values) for values in sorted(hourly.values()))
        for day, hourly in by_day_and_hour.items()
        if hourly
    }


def _precipitation_mm(
    row: dict[str, str],
    *,
    source_version: str,
) -> tuple[float | None, bool]:
    """Normalize daily liquid precipitation and preserve trace-rain state.

    Args:
        row: NOAA daily summary row.
        source_version: NOAA archive generation; ``LCDv1`` values are inches.

    Returns:
        Millimetres plus a trace-rain flag, or ``(None, False)`` for invalid input.
    """

    raw_value = row.get("DailyPrecipitation", "")
    if not isinstance(raw_value, str):
        return None, False
    cleaned = raw_value.strip().upper()
    if cleaned == "T":
        return 0.0, True
    value = _finite_number(cleaned)
    if value is None:
        return None, False
    value_mm = value * 25.4 if source_version == "LCDv1" else value
    if value_mm < 0 or value_mm > 2000:
        return None, False
    return value_mm, False


def normalize_archive_csv(
    csv_text: str,
    *,
    year: int,
    source_version: str,
) -> tuple[list[dict[str, Any]], bool]:
    """Convert one NOAA LCD CSV into one timestamped record per station day.

    Daily summary values take precedence. Missing daily temperature and humidity values use
    equal-weighted hourly means so duplicate special reports cannot overweight one hour.

    Args:
        csv_text: Decoded NOAA Local Climatological Data CSV.
        year: Calendar year accepted from the archive.
        source_version: NOAA archive generation controlling source units.

    Returns:
        Chronological telemetry records and whether the source schema exposes any UV field.

    Raises:
        ValueError: If an accepted archive date is not a valid calendar date.
    """

    reader = csv.DictReader(io.StringIO(csv_text))
    fieldnames = reader.fieldnames or []
    rows = [dict(row) for row in reader]
    uv_available = any("UV" in field.upper() for field in fieldnames)
    hourly_humidity = _hourly_humidity_by_day(rows)
    hourly_temperature = _hourly_temperature_by_day(
        rows,
        source_version=source_version,
    )
    daily_rows: dict[str, dict[str, str]] = {}
    for row in rows:
        if row.get("REPORT_TYPE", "").strip() != "SOD":
            continue
        date_text = row.get("DATE", "")
        if not date_text.startswith(f"{year:04d}-"):
            continue
        daily_rows[date_text[:10]] = row

    records: list[dict[str, Any]] = []
    archive_days = sorted(set(daily_rows) | set(hourly_temperature) | set(hourly_humidity))
    cumulative_gdd = 0.0
    for day_text in archive_days:
        row = daily_rows.get(day_text, {})
        values: dict[str, float | bool] = {}
        temperature_c = _temperature_celsius(
            row.get("DailyAverageDryBulbTemperature"),
            source_version=source_version,
        )
        if temperature_c is None:
            temperature_c = hourly_temperature.get(day_text)
        if temperature_c is not None:
            values[AIR_TEMPERATURE_KEY] = round(temperature_c, 4)
            daily_gdd = max(0.0, temperature_c - BASE_TEMPERATURE_C) * 1.8
            cumulative_gdd += daily_gdd
            values[KSTS_DAILY_GDD_KEY] = round(daily_gdd, 5)
            values[KSTS_CUMULATIVE_GDD_KEY] = round(cumulative_gdd, 5)
        humidity = _bounded_number(
            row.get("DailyAverageRelativeHumidity"),
            minimum=0,
            maximum=100,
        )
        if humidity is None:
            humidity = hourly_humidity.get(day_text)
        if humidity is not None:
            values[RELATIVE_HUMIDITY_KEY] = round(humidity, 4)
        precipitation_mm, trace = _precipitation_mm(
            row,
            source_version=source_version,
        )
        if precipitation_mm is not None:
            values[DAILY_PRECIPITATION_KEY] = round(precipitation_mm, 4)
            values[PRECIPITATION_TRACE_KEY] = trace
        if values:
            records.append({"ts": _daily_timestamp(day_text), "values": values})
    records.sort(key=lambda record: record["ts"])
    return records, uv_available


__all__ = [
    "AIR_TEMPERATURE_KEY",
    "DAILY_PRECIPITATION_KEY",
    "KSTS_CUMULATIVE_GDD_KEY",
    "KSTS_DAILY_GDD_KEY",
    "PRECIPITATION_TRACE_KEY",
    "RELATIVE_HUMIDITY_KEY",
    "normalize_archive_csv",
]
