"""Define the shared source, tracked-season, and calendar contract for GDD workflows.

The vineyard timezone, canonical temperature devices, base threshold, accumulation rule, and
timestamp placement are inert policy used by telemetry readers, pure GDD builders, dashboard
materialization, and tenant widget assets. Keeping them here prevents transport and
widget-composition modules from becoming configuration owners.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
KSTS_DEVICE_ID = "30ce38f0-8b72-11f1-8f07-39f8212df08f"
AIR_TEMPERATURE_KEY = "airTemperature"
BASE_TEMPERATURE_C = 10.0
DAY_MS = 86_400_000
FIRST_GDD_SEASON_YEAR = 2020
LATEST_GDD_SEASON_YEAR = 2026
ATMOS_GDD_SEASON_YEARS = (LATEST_GDD_SEASON_YEAR,)
SEASON_START_MONTH = 1
SEASON_START_DAY = 1
SEASON_END_MONTH = 9
SEASON_END_DAY = 30
TIMEZONE_NAME = "America/Los_Angeles"
TIMEZONE = ZoneInfo(TIMEZONE_NAME)


def accumulate_gdd(
    mean_temperature_c: float,
    *,
    cumulative_gdd_f: float,
) -> tuple[float, float]:
    """Return one base-50-F daily contribution and its updated cumulative total.

    The returned values remain unrounded so telemetry serializers can apply their own stable
    precision without introducing cumulative rounding drift.

    Args:
        mean_temperature_c: Daily mean temperature in Celsius.
        cumulative_gdd_f: Unrounded season-to-date GDD total before this day.

    Returns:
        Unrounded daily GDD contribution and updated cumulative total in Fahrenheit-degree
        units.
    """

    daily_gdd_f = max(0.0, mean_temperature_c - BASE_TEMPERATURE_C) * 1.8
    return daily_gdd_f, cumulative_gdd_f + daily_gdd_f


def iter_dates(start_date: date, end_date: date) -> Iterable[date]:
    """Yield inclusive calendar dates in ascending order.

    Args:
        start_date: First calendar date to include.
        end_date: Final calendar date to include.

    Yields:
        Dates from ``start_date`` through ``end_date``.

    Raises:
        ValueError: If the start date follows the end date.
    """

    if start_date > end_date:
        raise ValueError("start_date must not be after end_date")
    current = start_date
    while current <= end_date:
        yield current
        current += timedelta(days=1)


def local_day_bounds(day: date) -> tuple[int, int]:
    """Return the inclusive Unix-millisecond bounds for one vineyard-local day.

    Args:
        day: Calendar date interpreted in the vineyard timezone.

    Returns:
        Inclusive start and end timestamps that preserve daylight-saving transitions.
    """

    start = datetime.combine(day, time.min, tzinfo=TIMEZONE)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=TIMEZONE)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000) - 1


def season_bounds(year: int) -> tuple[datetime, datetime]:
    """Return the inclusive-start and exclusive-end bounds for one GDD season.

    Args:
        year: Vineyard season year to resolve.

    Returns:
        Timezone-aware datetimes spanning January 1 through September 30.

    Raises:
        ValueError: If ``year`` is outside the range supported by ``datetime``.
    """

    start = datetime(
        year,
        SEASON_START_MONTH,
        SEASON_START_DAY,
        tzinfo=TIMEZONE,
    )
    end = datetime(
        year,
        SEASON_END_MONTH,
        SEASON_END_DAY,
        tzinfo=TIMEZONE,
    ) + timedelta(days=1)
    return start, end


def telemetry_timestamp(day: date) -> int:
    """Return the stable local-noon timestamp for one derived daily record.

    Args:
        day: Vineyard-local date represented by the record.

    Returns:
        Unix timestamp in milliseconds at 12:02 local time.
    """

    local_noon = datetime.combine(day, time(hour=12, minute=2), tzinfo=TIMEZONE)
    return int(local_noon.timestamp() * 1000)


__all__ = [
    "AIR_TEMPERATURE_KEY",
    "ATMOS_GDD_SEASON_YEARS",
    "ATMOS41_DEVICE_ID",
    "BASE_TEMPERATURE_C",
    "DAY_MS",
    "FIRST_GDD_SEASON_YEAR",
    "KSTS_DEVICE_ID",
    "LATEST_GDD_SEASON_YEAR",
    "SEASON_END_DAY",
    "SEASON_END_MONTH",
    "SEASON_START_DAY",
    "SEASON_START_MONTH",
    "TIMEZONE",
    "TIMEZONE_NAME",
    "accumulate_gdd",
    "iter_dates",
    "local_day_bounds",
    "season_bounds",
    "telemetry_timestamp",
]
