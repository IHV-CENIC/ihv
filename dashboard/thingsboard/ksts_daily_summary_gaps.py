"""Retrieve official NCEI daily KSTS temperatures for local archive gaps."""

from __future__ import annotations

from collections.abc import Callable
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import urlencode

from dashboard.environmental_source_http import get_json as _http_get_json
from dashboard.thingsboard.gdd_daily_contract import TIMEZONE
from dashboard.thingsboard.ksts_archive_normalization import (
    AIR_TEMPERATURE_KEY,
    DAILY_TIMESTAMP_HOUR,
    DAILY_TIMESTAMP_MINUTE,
)


NCEI_DATA_URL = "https://www.ncei.noaa.gov/access/services/data/v1"
KSTS_STATION_ID = "USW00023213"
SOURCE_KEY = "kstsTemperatureSource"
NCEI_USER_AGENT = "IHV vineyard weather archive (https://ihv.ucdavis.edu)"

_JsonFetcher = Callable[[str], object]


@dataclass(frozen=True)
class KstsDailySummary:
    """One official daily temperature and its explicit derivation source.

    Attributes:
        day: Calendar day represented by the source summary.
        mean_temperature_c: Daily mean air temperature in degrees Celsius.
        source: Human-readable NCEI field or derivation used for the value.
    """

    day: date
    mean_temperature_c: float
    source: str


def daily_summary_url(start_date: date, end_date: date) -> str:
    """Build the official metric NCEI Daily Summaries request URL.

    Args:
        start_date: First inclusive daily-summary date.
        end_date: Last inclusive daily-summary date.

    Returns:
        NCEI URL bounded to KSTS and the supported temperature fields.
    """

    query = urlencode(
        {
            "dataset": "daily-summaries",
            "dataTypes": "TAVG,TMAX,TMIN",
            "stations": KSTS_STATION_ID,
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "format": "json",
            "units": "metric",
            "includeAttributes": "false",
        }
    )
    return f"{NCEI_DATA_URL}?{query}"


def _finite_temperature(raw_value: object) -> float | None:
    """Parse one physically bounded Celsius temperature.

    Args:
        raw_value: Candidate numeric source value.

    Returns:
        Finite Celsius value from -80 through 60, or ``None`` when unusable.
    """

    if isinstance(raw_value, bool):
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and -80 <= value <= 60 else None


def normalize_daily_summaries(payload: object) -> tuple[KstsDailySummary, ...]:
    """Prefer TAVG and otherwise use the equal mean of daily TMIN/TMAX.

    Args:
        payload: Decoded NCEI Daily Summaries response.

    Returns:
        Unique usable KSTS summaries in ascending date order.

    Raises:
        ValueError: If the response is not a list or repeats a usable KSTS date.
    """

    if not isinstance(payload, list):
        raise ValueError("NCEI Daily Summaries response is not a list")
    summaries: dict[date, KstsDailySummary] = {}
    for item in payload:
        if not isinstance(item, dict) or item.get("STATION") != KSTS_STATION_ID:
            continue
        raw_day = item.get("DATE")
        if not isinstance(raw_day, str):
            continue
        try:
            day = date.fromisoformat(raw_day[:10])
        except ValueError:
            continue
        temperature = _finite_temperature(item.get("TAVG"))
        source = "NCEI Daily Summaries TAVG"
        if temperature is None:
            minimum = _finite_temperature(item.get("TMIN"))
            maximum = _finite_temperature(item.get("TMAX"))
            if minimum is None or maximum is None:
                continue
            temperature = (minimum + maximum) / 2
            source = "NCEI Daily Summaries TMIN/TMAX mean"
        if day in summaries:
            raise ValueError(f"NCEI Daily Summaries returned duplicate KSTS date {day}")
        summaries[day] = KstsDailySummary(
            day=day,
            mean_temperature_c=round(temperature, 4),
            source=source,
        )
    return tuple(summaries[day] for day in sorted(summaries))


def fetch_daily_summaries(
    start_date: date,
    end_date: date,
    *,
    fetch_json: _JsonFetcher | None = None,
) -> tuple[KstsDailySummary, ...]:
    """Download and normalize an inclusive official KSTS daily range.

    Args:
        start_date: First daily-summary date to request.
        end_date: Last daily-summary date to request.
        fetch_json: Optional JSON reader used instead of production HTTP transport.

    Returns:
        Validated KSTS summaries ordered by date.

    Raises:
        ValueError: If the source response is not a valid summary list.
        OSError: If the source request cannot be completed.
    """

    url = daily_summary_url(start_date, end_date)
    payload = (
        fetch_json(url)
        if fetch_json is not None
        else _http_get_json(
            url,
            headers={"User-Agent": NCEI_USER_AGENT},
            timeout_seconds=60,
        )
    )
    return normalize_daily_summaries(payload)


def summary_timestamp(day: date) -> int:
    """Use the same local 12:01 timestamp as the canonical KSTS archive.

    Args:
        day: KSTS calendar day to position on the telemetry timeline.

    Returns:
        Canonical epoch-millisecond timestamp in the archive timezone.
    """

    timestamp = datetime(
        day.year,
        day.month,
        day.day,
        DAILY_TIMESTAMP_HOUR,
        DAILY_TIMESTAMP_MINUTE,
        tzinfo=TIMEZONE,
    )
    return int(timestamp.timestamp() * 1000)


def missing_summary_records(
    summaries: tuple[KstsDailySummary, ...],
    *,
    known_dates: set[date],
) -> list[dict[str, Any]]:
    """Build telemetry only for dates absent from the live KSTS reference device.

    Args:
        summaries: Official summaries considered for gap insertion.
        known_dates: Dates already present on the reference device.

    Returns:
        Timestamped telemetry records for missing dates in summary order.
    """

    return [
        {
            "ts": summary_timestamp(summary.day),
            "values": {
                AIR_TEMPERATURE_KEY: summary.mean_temperature_c,
                SOURCE_KEY: summary.source,
            },
        }
        for summary in summaries
        if summary.day not in known_dates
    ]


__all__ = [
    "KSTS_STATION_ID",
    "SOURCE_KEY",
    "KstsDailySummary",
    "daily_summary_url",
    "fetch_daily_summaries",
    "missing_summary_records",
    "normalize_daily_summaries",
    "summary_timestamp",
]
