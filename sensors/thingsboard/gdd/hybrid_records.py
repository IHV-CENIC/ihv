"""Build pure ATMOS/KSTS growing-degree-day telemetry records.

This module owns temperature-source selection, output telemetry keys, and deterministic record
serialization while reusing the canonical GDD calculation contract. Source reads and
authenticated ThingsBoard effects remain in
:mod:`sensors.thingsboard.gdd.hybrid_temperatures`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date
from typing import Any

from sensors.thingsboard.gdd.daily_contract import (
    accumulate_gdd as _accumulate_gdd,
    telemetry_timestamp as _telemetry_timestamp,
)
from sensors.thingsboard.gdd.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY as _KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY as _KSTS_DAILY_GDD_KEY,
)


DAILY_GDD_KEY = "dailyGddKstsGapFilled"
CUMULATIVE_GDD_KEY = "cumulativeGddKstsGapFilled"
MEAN_TEMPERATURE_KEY = "gddDailyMeanTemperature"
TEMPERATURE_SOURCE_KEY = "gddTemperatureSource"
ATMOS_SOURCE = "ATMOS41"
KSTS_SOURCE = "KSTS"


def build_hybrid_records(
    temperatures: Iterable[tuple[date, float | None, float | None]],
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Prefer ATMOS daily means, fill gaps from KSTS, and accumulate base-50 GDD.

    Args:
        temperatures: Date, ATMOS mean, and KSTS mean tuples in series order.

    Returns:
        Derived telemetry records, dates filled from KSTS, and dates unresolved by either
        source.
    """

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

        daily_gdd, cumulative_gdd = _accumulate_gdd(
            temperature,
            cumulative_gdd_f=cumulative_gdd,
        )
        records.append(
            {
                "ts": _telemetry_timestamp(day),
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
    """Build a KSTS-only cumulative series through its last contiguous day.

    Args:
        temperatures: Date and KSTS mean-temperature tuples in series order.

    Returns:
        Derived KSTS GDD records and every date without a finite source temperature. Records
        after the first gap are omitted to avoid a falsely low cumulative series.
    """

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
        daily_gdd, cumulative_gdd = _accumulate_gdd(
            temperature,
            cumulative_gdd_f=cumulative_gdd,
        )
        records.append(
            {
                "ts": _telemetry_timestamp(day),
                "values": {
                    _KSTS_DAILY_GDD_KEY: round(daily_gdd, 5),
                    _KSTS_CUMULATIVE_GDD_KEY: round(cumulative_gdd, 5),
                },
            }
        )
    return records, unresolved_dates


__all__ = [
    "ATMOS_SOURCE",
    "CUMULATIVE_GDD_KEY",
    "DAILY_GDD_KEY",
    "KSTS_SOURCE",
    "MEAN_TEMPERATURE_KEY",
    "TEMPERATURE_SOURCE_KEY",
    "build_hybrid_records",
    "build_ksts_gdd_records",
]
