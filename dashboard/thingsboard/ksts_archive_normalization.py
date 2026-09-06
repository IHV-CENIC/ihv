"""Serialize recovered NOAA KSTS daily observations as telemetry records.

Daily observation recovery belongs to ``ksts_archive_observations``. This module owns stable
local-day timestamps, telemetry keys, rounding, and record serialization while reusing the
canonical GDD calculation contract.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from dashboard.thingsboard.ksts_archive_observations import (
    KstsDailyObservation as _KstsDailyObservation,
    parse_ksts_daily_observations as _parse_ksts_daily_observations,
)
from dashboard.thingsboard.gdd_daily_contract import (
    TIMEZONE as _TIMEZONE,
    accumulate_gdd as _accumulate_gdd,
)


DAILY_TIMESTAMP_HOUR = 12
DAILY_TIMESTAMP_MINUTE = 1
AIR_TEMPERATURE_KEY = "airTemperature"
RELATIVE_HUMIDITY_KEY = "relativeHumidity"
DAILY_PRECIPITATION_KEY = "dailyPrecipitation"
PRECIPITATION_TRACE_KEY = "dailyPrecipitationTrace"
KSTS_DAILY_GDD_KEY = "dailyGddBase50F"
KSTS_CUMULATIVE_GDD_KEY = "cumulativeGddBase50F"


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
        tzinfo=_TIMEZONE,
    )
    return int(day.timestamp() * 1000)


def normalize_archive_csv(
    csv_text: str,
    *,
    year: int,
    source_version: str,
) -> tuple[list[dict[str, Any]], bool]:
    """Convert one NOAA LCD CSV into one timestamped record per station day.

    Args:
        csv_text: Decoded NOAA Local Climatological Data CSV.
        year: Calendar year accepted from the archive.
        source_version: NOAA archive generation controlling source units.

    Returns:
        Chronological telemetry records and whether the source schema exposes any UV field.

    Raises:
        ValueError: If an accepted archive date is not a valid calendar date.
    """

    observations, uv_available = _parse_ksts_daily_observations(
        csv_text,
        year=year,
        source_version=source_version,
    )
    records: list[dict[str, Any]] = []
    cumulative_gdd = 0.0
    for observation in observations:
        values, cumulative_gdd = _telemetry_values(
            observation,
            cumulative_gdd=cumulative_gdd,
        )
        if values:
            records.append({"ts": _daily_timestamp(observation.day_text), "values": values})
    return records, uv_available


def _telemetry_values(
    observation: _KstsDailyObservation,
    *,
    cumulative_gdd: float,
) -> tuple[dict[str, float | bool], float]:
    """Project one day into telemetry values and carry the season total forward.

    A day with no temperature contributes no growing degrees, so the running total
    passes through unchanged rather than resetting.

    Args:
        observation: One day of archive observations.
        cumulative_gdd: Season total before this day.

    Returns:
        The telemetry values for the day and the season total after it.
    """

    values: dict[str, float | bool] = {}
    if observation.temperature_c is not None:
        values[AIR_TEMPERATURE_KEY] = round(observation.temperature_c, 4)
        daily_gdd, cumulative_gdd = _accumulate_gdd(
            observation.temperature_c,
            cumulative_gdd_f=cumulative_gdd,
        )
        values[KSTS_DAILY_GDD_KEY] = round(daily_gdd, 5)
        values[KSTS_CUMULATIVE_GDD_KEY] = round(cumulative_gdd, 5)
    if observation.humidity is not None:
        values[RELATIVE_HUMIDITY_KEY] = round(observation.humidity, 4)
    if observation.precipitation_mm is not None:
        values[DAILY_PRECIPITATION_KEY] = round(observation.precipitation_mm, 4)
        values[PRECIPITATION_TRACE_KEY] = observation.precipitation_trace
    return values, cumulative_gdd


__all__ = [
    "AIR_TEMPERATURE_KEY",
    "DAILY_PRECIPITATION_KEY",
    "KSTS_CUMULATIVE_GDD_KEY",
    "KSTS_DAILY_GDD_KEY",
    "PRECIPITATION_TRACE_KEY",
    "RELATIVE_HUMIDITY_KEY",
    "normalize_archive_csv",
]
