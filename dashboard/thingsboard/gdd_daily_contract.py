"""Define the shared source and calendar contract for daily GDD workflows.

The vineyard timezone, canonical temperature devices, base threshold, and timestamp placement
are inert policy used by telemetry readers, pure GDD builders, and dashboard materialization.
Keeping them here lets those consumers avoid importing ThingsBoard transport code.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
KSTS_DEVICE_ID = "30ce38f0-8b72-11f1-8f07-39f8212df08f"
AIR_TEMPERATURE_KEY = "airTemperature"
BASE_TEMPERATURE_C = 10.0
TIMEZONE = ZoneInfo("America/Los_Angeles")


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
    "ATMOS41_DEVICE_ID",
    "BASE_TEMPERATURE_C",
    "KSTS_DEVICE_ID",
    "TIMEZONE",
    "iter_dates",
    "local_day_bounds",
    "telemetry_timestamp",
]
