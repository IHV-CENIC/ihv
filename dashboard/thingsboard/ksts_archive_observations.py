"""Recover typed daily observations from NOAA KSTS archive CSV rows."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from statistics import fmean

from scripts import numeric_values as _numeric_values


@dataclass(frozen=True)
class KstsDailyObservation:
    """One recovered KSTS station day before telemetry serialization.

    Attributes:
        day_text: ISO calendar date in ``YYYY-MM-DD`` form.
        temperature_c: Daily mean air temperature in Celsius, when available.
        humidity: Daily mean relative humidity percentage, when available.
        precipitation_mm: Daily liquid precipitation in millimetres, when available.
        precipitation_trace: Whether a zero precipitation value represents trace rain.
    """

    day_text: str
    temperature_c: float | None
    humidity: float | None
    precipitation_mm: float | None
    precipitation_trace: bool


def parse_ksts_daily_observations(
    csv_text: str,
    *,
    year: int,
    source_version: str,
) -> tuple[list[KstsDailyObservation], bool]:
    """Parse one NOAA LCD CSV into chronological daily station observations.

    Daily summary values take precedence. Missing daily temperature and humidity values use
    equal-weighted hourly means so duplicate special reports cannot overweight one hour.

    Args:
        csv_text: Decoded NOAA Local Climatological Data CSV.
        year: Calendar year accepted from the archive.
        source_version: NOAA archive generation controlling source units.

    Returns:
        Chronological recovered observations and whether the schema exposes any UV field.
    """

    reader = csv.DictReader(io.StringIO(csv_text))
    fieldnames = reader.fieldnames or []
    rows = [dict(row) for row in reader]
    daily_rows = _daily_summary_rows(rows, year=year)
    hourly_humidity = _hourly_humidity_by_day(rows)
    hourly_temperature = _hourly_temperature_by_day(
        rows,
        source_version=source_version,
    )
    archive_days = sorted(set(daily_rows) | set(hourly_temperature) | set(hourly_humidity))
    observations = [
        _daily_observation(
            day_text,
            row=daily_rows.get(day_text, {}),
            hourly_temperature=hourly_temperature,
            hourly_humidity=hourly_humidity,
            source_version=source_version,
        )
        for day_text in archive_days
    ]
    uv_available = any("UV" in field.upper() for field in fieldnames)
    return observations, uv_available


def _finite_number(raw_value: object) -> float | None:
    """Read one archive field as a finite number, treating blank text as absent."""

    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    return _numeric_values.finite_float(raw_value)


def _bounded_number(
    raw_value: object,
    *,
    minimum: float,
    maximum: float,
) -> float | None:
    """Read one archive field only when it falls inside its physical range.

    A reading outside the range is a station fault rather than weather, so it reports
    as absent instead of entering the daily mean.
    """

    value = _finite_number(raw_value)
    if value is None or value < minimum or value > maximum:
        return None
    return value


def _hourly_humidity_by_day(rows: Iterable[dict[str, str]]) -> dict[str, float]:
    """Average the hourly relative humidity for each day, ignoring out-of-range rows."""

    return _hourly_mean_by_day(
        rows,
        value_from_row=lambda row: _bounded_number(
            row.get("HourlyRelativeHumidity"),
            minimum=0,
            maximum=100,
        ),
    )


def _temperature_celsius(
    raw_value: object,
    *,
    source_version: str,
) -> float | None:
    """Read one temperature in Celsius, converting when the archive version is imperial.

    The archive changed units between versions, so the recorded source version decides
    whether a conversion is needed.

    Args:
        raw_value: Raw archive field.
        source_version: Archive version the row came from.

    Returns:
        The temperature in Celsius, or None when the field is unusable.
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
    """Average the hourly temperature for each day, in Celsius."""

    return _hourly_mean_by_day(
        rows,
        value_from_row=lambda row: _temperature_celsius(
            row.get("HourlyDryBulbTemperature"),
            source_version=source_version,
        ),
    )


def _hourly_mean_by_day(
    rows: Iterable[dict[str, str]],
    *,
    value_from_row: Callable[[dict[str, str]], float | None],
) -> dict[str, float]:
    """Build daily means with equal weight for each represented station hour."""

    by_day_and_hour: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        date_text = row.get("DATE", "")
        value = value_from_row(row)
        if len(date_text) < 13 or value is None:
            continue
        by_day_and_hour[date_text[:10]][date_text[:13]].append(value)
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
    """Read one day's precipitation in millimetres, and whether it was a trace.

    The archive records an unmeasurably small amount as a trace marker rather than a
    number, so the two are reported separately.

    Args:
        row: One daily summary row.
        source_version: Archive version the row came from.

    Returns:
        The measured amount, or None, and whether the day was a trace.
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


def _daily_summary_rows(
    rows: Iterable[dict[str, str]],
    *,
    year: int,
) -> dict[str, dict[str, str]]:
    """Index the archive's daily summary rows by day, for one year.

    Only summary-of-day rows are kept, because the archive interleaves them with the
    hourly observations they summarize.

    Args:
        rows: Decoded archive rows.
        year: Year the rows belong to.

    Returns:
        One summary row per day, keyed by date.
    """

    daily_rows: dict[str, dict[str, str]] = {}
    for row in rows:
        if row.get("REPORT_TYPE", "").strip() != "SOD":
            continue
        date_text = row.get("DATE", "")
        if date_text.startswith(f"{year:04d}-"):
            daily_rows[date_text[:10]] = row
    return daily_rows


def _daily_observation(
    day_text: str,
    *,
    row: dict[str, str],
    hourly_temperature: dict[str, float],
    hourly_humidity: dict[str, float],
    source_version: str,
) -> KstsDailyObservation:
    """Build one day's observation from its summary row and hourly means.

    Args:
        day_text: Day in ISO form.
        row: That day's summary row.
        hourly_temperature: Daily mean temperature from the hourly rows.
        hourly_humidity: Daily mean humidity from the hourly rows.
        source_version: Archive version the rows came from.

    Returns:
        The day's observation.
    """
    temperature_c = _temperature_celsius(
        row.get("DailyAverageDryBulbTemperature"),
        source_version=source_version,
    )
    if temperature_c is None:
        temperature_c = hourly_temperature.get(day_text)
    humidity = _bounded_number(
        row.get("DailyAverageRelativeHumidity"),
        minimum=0,
        maximum=100,
    )
    if humidity is None:
        humidity = hourly_humidity.get(day_text)
    precipitation_mm, precipitation_trace = _precipitation_mm(
        row,
        source_version=source_version,
    )
    return KstsDailyObservation(
        day_text=day_text,
        temperature_c=temperature_c,
        humidity=humidity,
        precipitation_mm=precipitation_mm,
        precipitation_trace=precipitation_trace,
    )


__all__ = ["KstsDailyObservation", "parse_ksts_daily_observations"]
