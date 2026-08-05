"""Retrieve official NCEI daily KSTS temperatures for local archive gaps."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from dashboard.thingsboard.ksts_archive_normalization import (
    AIR_TEMPERATURE_KEY,
    DAILY_TIMESTAMP_HOUR,
    DAILY_TIMESTAMP_MINUTE,
    TIMEZONE,
)


NCEI_DATA_URL = "https://www.ncei.noaa.gov/access/services/data/v1"
KSTS_STATION_ID = "USW00023213"
SOURCE_KEY = "kstsTemperatureSource"
NCEI_USER_AGENT = "IHV vineyard weather archive (https://ihv.ucdavis.edu)"


@dataclass(frozen=True)
class KstsDailySummary:
    """One official daily temperature and its explicit derivation source."""

    day: date
    mean_temperature_c: float
    source: str


def daily_summary_url(start_date: date, end_date: date) -> str:
    """Build the official metric NCEI Daily Summaries request URL."""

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
    """Parse one physically bounded Celsius temperature."""

    if isinstance(raw_value, bool):
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and -80 <= value <= 60 else None


def normalize_daily_summaries(payload: object) -> tuple[KstsDailySummary, ...]:
    """Prefer TAVG and otherwise use the equal mean of daily TMIN/TMAX."""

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


def fetch_daily_summaries(start_date: date, end_date: date) -> tuple[KstsDailySummary, ...]:
    """Download and normalize an inclusive official KSTS daily range."""

    url = daily_summary_url(start_date, end_date)
    request = Request(url, headers={"User-Agent": NCEI_USER_AGENT})
    with urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return normalize_daily_summaries(payload)


def summary_timestamp(day: date) -> int:
    """Use the same local 12:01 timestamp as the canonical KSTS archive."""

    timestamp = datetime(
        day.year,
        day.month,
        day.day,
        DAILY_TIMESTAMP_HOUR,
        DAILY_TIMESTAMP_MINUTE,
        tzinfo=ZoneInfo(TIMEZONE),
    )
    return int(timestamp.timestamp() * 1000)


def missing_summary_records(
    summaries: tuple[KstsDailySummary, ...],
    *,
    known_dates: set[date],
) -> list[dict[str, Any]]:
    """Build telemetry only for dates absent from the live KSTS reference device."""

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
