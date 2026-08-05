"""Build auditable KSTS-gap-filled air and soil GDD telemetry by block."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from dashboard.thingsboard.block_gdd_sources import BlockGddSources
from dashboard.thingsboard.hybrid_gdd_backfill import (
    BASE_TEMPERATURE_C,
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    MEAN_TEMPERATURE_KEY,
    TEMPERATURE_SOURCE_KEY,
    telemetry_timestamp,
)


BLOCK_DAILY_GDD_KEY = "blockDailyGddKstsGapFilled"
BLOCK_CUMULATIVE_GDD_KEY = "blockCumulativeGddKstsGapFilled"
BLOCK_MEAN_TEMPERATURE_KEY = "blockGddDailyMeanTemperature"
BLOCK_TEMPERATURE_SOURCE_KEY = "blockGddTemperatureSource"
BLOCK_SOIL_DAILY_GDD_KEY = "blockDailySoilGddKstsGapFilled"
BLOCK_SOIL_CUMULATIVE_GDD_KEY = "blockCumulativeSoilGddKstsGapFilled"
BLOCK_SOIL_MEAN_TEMPERATURE_KEY = "blockGddDailyMeanSoilTemperature"
BLOCK_SOIL_TEMPERATURE_SOURCE_KEY = "blockGddSoilTemperatureSource"
SOIL_DAILY_GDD_KEY = "dailySoilGddKstsGapFilled"
SOIL_CUMULATIVE_GDD_KEY = "cumulativeSoilGddKstsGapFilled"
SOIL_MEAN_TEMPERATURE_KEY = "gddDailyMeanSoilTemperature"
SOIL_TEMPERATURE_SOURCE_KEY = "gddSoilTemperatureSource"
KSTS_SOURCE = "KSTS"
CO2_KSTS_OFFSET_C = 0
KSTS_CO2_CORRECTED_SOURCE = f"KSTS-corrected(+{CO2_KSTS_OFFSET_C}C)"
SOIL_KSTS_OFFSET_C = 4
KSTS_SOIL_CORRECTED_SOURCE = f"KSTS-corrected(+{SOIL_KSTS_OFFSET_C}C)"

DailyKeyMeans = Mapping[str, Mapping[str, Mapping[date, float]]]


@dataclass(frozen=True)
class CorrectedGddPoint:
    """One materialized daily temperature and its GDD contribution."""

    day: date
    mean_temperature_c: float
    daily_gdd_f: float
    cumulative_gdd_f: float
    source: str


@dataclass(frozen=True)
class CorrectedGddSeries:
    """One complete-until-gap GDD series plus its correction evidence."""

    points: tuple[CorrectedGddPoint, ...]
    corrected_dates: tuple[str, ...]
    unresolved_dates: tuple[str, ...]


@dataclass(frozen=True)
class BlockGddPlan:
    """Telemetry records and per-series evidence ready for preview or apply."""

    records_by_device: dict[str, list[dict[str, Any]]]
    series: dict[str, CorrectedGddSeries]


def _finite(value: float | None) -> float | None:
    """Return a finite numeric value or ``None``."""

    if value is None:
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def build_corrected_gdd_series(
    days: Iterable[date],
    *,
    source_components: Sequence[Mapping[date, float]],
    ksts_temperatures: Mapping[date, float],
    source_label: str,
    fallback_components: Sequence[Mapping[date, float]] | None = None,
    fallback_source_label: str = KSTS_SOURCE,
) -> CorrectedGddSeries:
    """Average components, substitute KSTS per missing component, and accumulate GDD.

    The series stops after the first day that cannot be resolved. Continuing after an
    unresolved day would display a permanently understated cumulative value.

    Args:
        days: Vineyard-local dates in ascending order.
        source_components: One daily-temperature map per averaged sensor or probe.
        ksts_temperatures: Daily KSTS fallback temperatures.
        source_label: Source name stored when all components are available.
        fallback_components: Optional component-specific corrected fallback maps.
        fallback_source_label: Source label used whenever a fallback is present.

    Returns:
        Corrected daily points and auditable corrected/unresolved date lists.

    Raises:
        ValueError: If no source components are supplied.
    """

    if not source_components:
        raise ValueError("At least one source component is required")
    if fallback_components is None:
        fallback_components = tuple(ksts_temperatures for _ in source_components)
    if len(fallback_components) != len(source_components):
        raise ValueError("Fallback components must match source components")
    points: list[CorrectedGddPoint] = []
    corrected_dates: list[str] = []
    unresolved_dates: list[str] = []
    cumulative_gdd = 0.0
    series_complete = True
    for day in days:
        values: list[float] = []
        original_count = 0
        for component, fallback_component in zip(
            source_components,
            fallback_components,
            strict=True,
        ):
            value = _finite(component.get(day))
            if value is not None:
                original_count += 1
                values.append(value)
            else:
                fallback = _finite(fallback_component.get(day))
                if fallback is not None:
                    values.append(fallback)
                else:
                    unresolved_dates.append(day.isoformat())
                    series_complete = False
                    break
        if len(values) != len(source_components) or not series_complete:
            continue

        if original_count == len(source_components):
            source = source_label
        elif original_count == 0:
            source = fallback_source_label
            corrected_dates.append(day.isoformat())
        else:
            source = f"{source_label}+{fallback_source_label}"
            corrected_dates.append(day.isoformat())
        mean_temperature = sum(values) / len(values)
        daily_gdd = max(0.0, mean_temperature - BASE_TEMPERATURE_C) * 1.8
        cumulative_gdd += daily_gdd
        points.append(
            CorrectedGddPoint(
                day=day,
                mean_temperature_c=round(mean_temperature, 5),
                daily_gdd_f=round(daily_gdd, 5),
                cumulative_gdd_f=round(cumulative_gdd, 5),
                source=source,
            )
        )
    return CorrectedGddSeries(
        points=tuple(points),
        corrected_dates=tuple(corrected_dates),
        unresolved_dates=tuple(unresolved_dates),
    )


def build_soil_ksts_fallback(
    ksts_temperatures: Mapping[date, float],
) -> dict[date, float]:
    """Apply the shared integer soil offset to every finite KSTS temperature."""

    adjusted: dict[date, float] = {}
    for day, raw_temperature in ksts_temperatures.items():
        temperature = _finite(raw_temperature)
        if temperature is None:
            continue
        adjusted[day] = temperature + SOIL_KSTS_OFFSET_C
    return adjusted


def build_co2_ksts_fallback(
    ksts_temperatures: Mapping[date, float],
) -> dict[date, float]:
    """Build the shared integer-offset KSTS baseline for every CO2 series."""

    adjusted: dict[date, float] = {}
    for day, raw_temperature in ksts_temperatures.items():
        temperature = _finite(raw_temperature)
        if temperature is not None:
            adjusted[day] = temperature + CO2_KSTS_OFFSET_C
    return adjusted


def _key_daily_means(
    daily_means: DailyKeyMeans,
    *,
    device_id: str,
    key: str,
) -> Mapping[date, float]:
    """Return one device/key daily map, using an empty map for absent telemetry."""

    return daily_means.get(device_id, {}).get(key, {})


def _point_values(
    point: CorrectedGddPoint,
    *,
    daily_key: str,
    cumulative_key: str,
    mean_key: str,
    source_key: str,
) -> dict[str, float | str]:
    """Map one point onto one telemetry key family."""

    return {
        daily_key: point.daily_gdd_f,
        cumulative_key: point.cumulative_gdd_f,
        mean_key: point.mean_temperature_c,
        source_key: point.source,
    }


def build_block_gdd_plan(
    sources: Sequence[BlockGddSources],
    *,
    days: Iterable[date],
    daily_means: DailyKeyMeans,
    ksts_temperatures: Mapping[date, float],
) -> BlockGddPlan:
    """Build source-device telemetry for block, slope, and quad-soil GDD curves.

    Generic corrected air GDD fields are written to each CO2 device. The block-average
    air fields are written once to the block's upslope CO2 device, corrected soil fields are
    written to each slope's direct soil device, and the equal-slope block-soil fields are
    written to the upslope soil device. Multi-probe devices are equal-weighted before each
    slope is equal-weighted into its block.
    """

    ordered_days = tuple(days)
    records: dict[str, dict[int, dict[str, Any]]] = {}
    series_report: dict[str, CorrectedGddSeries] = {}
    co2_ksts_fallback = build_co2_ksts_fallback(ksts_temperatures)
    soil_ksts_fallback = build_soil_ksts_fallback(ksts_temperatures)

    def add_series(
        *,
        device_id: str,
        series: CorrectedGddSeries,
        daily_key: str,
        cumulative_key: str,
        mean_key: str,
        source_key: str,
    ) -> None:
        device_records = records.setdefault(device_id, {})
        for point in series.points:
            timestamp = telemetry_timestamp(point.day)
            record = device_records.setdefault(timestamp, {"ts": timestamp, "values": {}})
            record["values"].update(
                _point_values(
                    point,
                    daily_key=daily_key,
                    cumulative_key=cumulative_key,
                    mean_key=mean_key,
                    source_key=source_key,
                )
            )

    for block_sources in sources:
        air_components: dict[str, Mapping[date, float]] = {}
        for slope, device in (
            ("upslope", block_sources.upslope),
            ("downslope", block_sources.downslope),
        ):
            component = _key_daily_means(
                daily_means,
                device_id=device.device_id,
                key=device.keys[0],
            )
            air_components[slope] = component
            air_series = build_corrected_gdd_series(
                ordered_days,
                source_components=(component,),
                ksts_temperatures=ksts_temperatures,
                source_label="EM500-CO2",
                fallback_components=(co2_ksts_fallback,),
                fallback_source_label=KSTS_CO2_CORRECTED_SOURCE,
            )
            series_report[f"{block_sources.block}:{slope}-air"] = air_series
            add_series(
                device_id=device.device_id,
                series=air_series,
                daily_key=DAILY_GDD_KEY,
                cumulative_key=CUMULATIVE_GDD_KEY,
                mean_key=MEAN_TEMPERATURE_KEY,
                source_key=TEMPERATURE_SOURCE_KEY,
            )

        block_series = build_corrected_gdd_series(
            ordered_days,
            source_components=(air_components["upslope"], air_components["downslope"]),
            ksts_temperatures=ksts_temperatures,
            source_label="EM500-CO2",
            fallback_components=(co2_ksts_fallback, co2_ksts_fallback),
            fallback_source_label=KSTS_CO2_CORRECTED_SOURCE,
        )
        series_report[f"{block_sources.block}:block-air"] = block_series
        add_series(
            device_id=block_sources.upslope.device_id,
            series=block_series,
            daily_key=BLOCK_DAILY_GDD_KEY,
            cumulative_key=BLOCK_CUMULATIVE_GDD_KEY,
            mean_key=BLOCK_MEAN_TEMPERATURE_KEY,
            source_key=BLOCK_TEMPERATURE_SOURCE_KEY,
        )

        soil_series_by_slope: dict[str, CorrectedGddSeries] = {}
        for slope, soil_device in (
            ("upslope", block_sources.upslope_soil),
            ("downslope", block_sources.downslope_soil),
        ):
            soil_components = tuple(
                _key_daily_means(
                    daily_means,
                    device_id=soil_device.device_id,
                    key=key,
                )
                for key in soil_device.keys
            )
            source_label = "SE0X" if soil_device.device_name.startswith("SE0X-") else "SE01"
            soil_series = build_corrected_gdd_series(
                ordered_days,
                source_components=soil_components,
                ksts_temperatures=ksts_temperatures,
                source_label=source_label,
                fallback_components=tuple(soil_ksts_fallback for _ in soil_components),
                fallback_source_label=KSTS_SOIL_CORRECTED_SOURCE,
            )
            series_report[f"{block_sources.block}:{slope}-soil"] = soil_series
            soil_series_by_slope[slope] = soil_series
            add_series(
                device_id=soil_device.device_id,
                series=soil_series,
                daily_key=SOIL_DAILY_GDD_KEY,
                cumulative_key=SOIL_CUMULATIVE_GDD_KEY,
                mean_key=SOIL_MEAN_TEMPERATURE_KEY,
                source_key=SOIL_TEMPERATURE_SOURCE_KEY,
            )

        block_soil_components = tuple(
            {
                point.day: point.mean_temperature_c
                for point in soil_series_by_slope[slope].points
            }
            for slope in ("upslope", "downslope")
        )
        block_soil_series = build_corrected_gdd_series(
            ordered_days,
            source_components=block_soil_components,
            ksts_temperatures=ksts_temperatures,
            source_label="Corrected slope-soil mean",
            fallback_components=(soil_ksts_fallback, soil_ksts_fallback),
            fallback_source_label=KSTS_SOIL_CORRECTED_SOURCE,
        )
        series_report[f"{block_sources.block}:block-soil"] = block_soil_series
        add_series(
            device_id=block_sources.upslope_soil.device_id,
            series=block_soil_series,
            daily_key=BLOCK_SOIL_DAILY_GDD_KEY,
            cumulative_key=BLOCK_SOIL_CUMULATIVE_GDD_KEY,
            mean_key=BLOCK_SOIL_MEAN_TEMPERATURE_KEY,
            source_key=BLOCK_SOIL_TEMPERATURE_SOURCE_KEY,
        )

    records_by_device = {
        device_id: [device_records[ts] for ts in sorted(device_records)]
        for device_id, device_records in sorted(records.items())
    }
    return BlockGddPlan(records_by_device=records_by_device, series=series_report)


__all__ = [
    "BLOCK_CUMULATIVE_GDD_KEY",
    "BLOCK_DAILY_GDD_KEY",
    "BLOCK_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_CUMULATIVE_GDD_KEY",
    "BLOCK_SOIL_DAILY_GDD_KEY",
    "BLOCK_SOIL_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_TEMPERATURE_SOURCE_KEY",
    "BLOCK_TEMPERATURE_SOURCE_KEY",
    "CO2_KSTS_OFFSET_C",
    "KSTS_CO2_CORRECTED_SOURCE",
    "KSTS_SOIL_CORRECTED_SOURCE",
    "SOIL_CUMULATIVE_GDD_KEY",
    "SOIL_DAILY_GDD_KEY",
    "SOIL_MEAN_TEMPERATURE_KEY",
    "SOIL_TEMPERATURE_SOURCE_KEY",
    "SOIL_KSTS_OFFSET_C",
    "BlockGddPlan",
    "CorrectedGddPoint",
    "CorrectedGddSeries",
    "build_block_gdd_plan",
    "build_co2_ksts_fallback",
    "build_corrected_gdd_series",
    "build_soil_ksts_fallback",
]
