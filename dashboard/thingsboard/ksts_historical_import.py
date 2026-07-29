"""Normalize NOAA KSTS Local Climatological Data into ThingsBoard telemetry."""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean
from typing import Any
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


KSTS_LCD_V1_STATION_ID = "72495723213"
KSTS_LCD_V2_STATION_ID = "USW00023213"
LCD_V2_FIRST_YEAR = 2025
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
NOAA_USER_AGENT = "IHV vineyard weather archive (https://ihv.ucdavis.edu)"

TextFetcher = Callable[[str], str]


@dataclass(frozen=True)
class ArchiveYear:
    """One downloaded and normalized KSTS archive year."""

    year: int
    source_version: str
    source_url: str
    records: list[dict[str, Any]]
    uv_available: bool


def archive_source(year: int) -> tuple[str, str]:
    """Return the canonical NOAA LCD source version and URL for one year."""

    if year < LCD_V2_FIRST_YEAR:
        return (
            "LCDv1",
            (
                "https://www.ncei.noaa.gov/data/local-climatological-data/"
                f"access/{year}/{KSTS_LCD_V1_STATION_ID}.csv"
            ),
        )
    return (
        "LCDv2",
        (
            "https://www.ncei.noaa.gov/oa/local-climatological-data/v2/"
            f"access/{year}/LCD_{KSTS_LCD_V2_STATION_ID}_{year}.csv"
        ),
    )


def fetch_text(url: str) -> str:
    """Download one NOAA archive file."""

    request = Request(url, headers={"User-Agent": NOAA_USER_AGENT})
    with urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8-sig")


def _finite_number(raw_value: object) -> float | None:
    """Parse one finite numeric station field."""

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
    """Parse one finite numeric value inside an inclusive physical bound."""

    value = _finite_number(raw_value)
    if value is None or value < minimum or value > maximum:
        return None
    return value


def _daily_timestamp(date_text: str) -> int:
    """Place a daily summary safely inside its local vineyard calendar day."""

    day = datetime.strptime(date_text[:10], "%Y-%m-%d").replace(
        hour=DAILY_TIMESTAMP_HOUR,
        minute=DAILY_TIMESTAMP_MINUTE,
        tzinfo=ZoneInfo(TIMEZONE),
    )
    return int(day.timestamp() * 1000)


def _hourly_humidity_by_day(rows: Iterable[dict[str, str]]) -> dict[str, float]:
    """Average station humidity by hour, then average equally across each day."""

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
    """Normalize one dry-bulb temperature to Celsius."""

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
    """Average station temperature by hour for missing daily summaries."""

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
    """Normalize daily liquid precipitation to millimetres and retain trace state."""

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
    """Convert one NOAA LCD CSV into one timestamped record per station day."""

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


def fetch_archive_year(
    year: int,
    *,
    fetch: TextFetcher = fetch_text,
) -> ArchiveYear:
    """Download and normalize one KSTS Local Climatological Data year."""

    source_version, source_url = archive_source(year)
    records, uv_available = normalize_archive_csv(
        fetch(source_url),
        year=year,
        source_version=source_version,
    )
    return ArchiveYear(
        year=year,
        source_version=source_version,
        source_url=source_url,
        records=records,
        uv_available=uv_available,
    )


def fetch_archive_range(
    start_year: int,
    end_year: int,
    *,
    fetch: TextFetcher = fetch_text,
) -> list[ArchiveYear]:
    """Download an inclusive sequence of KSTS archive years."""

    if start_year > end_year:
        raise ValueError("start_year must not be after end_year")
    return [fetch_archive_year(year, fetch=fetch) for year in range(start_year, end_year + 1)]


def archive_report(years: Iterable[ArchiveYear]) -> dict[str, Any]:
    """Summarize source coverage and normalized field counts."""

    archive_years = list(years)
    records = [record for year in archive_years for record in year.records]
    field_counts: dict[str, int] = defaultdict(int)
    for record in records:
        for key in record["values"]:
            field_counts[key] += 1
    return {
        "station": "KSTS",
        "years": [
            {
                "year": year.year,
                "sourceVersion": year.source_version,
                "sourceUrl": year.source_url,
                "records": len(year.records),
            }
            for year in archive_years
        ],
        "records": len(records),
        "fieldCounts": dict(sorted(field_counts.items())),
        "oldestTs": records[0]["ts"] if records else None,
        "newestTs": records[-1]["ts"] if records else None,
        "uv": {
            "available": any(year.uv_available for year in archive_years),
            "status": (
                "available"
                if any(year.uv_available for year in archive_years)
                else "not measured by the KSTS ASOS archive"
            ),
        },
    }


__all__ = [
    "AIR_TEMPERATURE_KEY",
    "ArchiveYear",
    "DAILY_PRECIPITATION_KEY",
    "KSTS_CUMULATIVE_GDD_KEY",
    "KSTS_DAILY_GDD_KEY",
    "PRECIPITATION_TRACE_KEY",
    "RELATIVE_HUMIDITY_KEY",
    "archive_report",
    "archive_source",
    "fetch_archive_range",
    "fetch_archive_year",
    "normalize_archive_csv",
]
