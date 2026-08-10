"""Compose corrected block-GDD series into per-device telemetry records.

This module owns telemetry key families, block and slope placement, series report identities,
and deterministic record ordering. The numerical correction policy remains in
:mod:`dashboard.thingsboard.block_gdd`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from dashboard.thingsboard.block_gdd import (
    KSTS_CO2_CORRECTED_SOURCE,
    KSTS_SOIL_CORRECTED_SOURCE,
    CorrectedGddPoint,
    CorrectedGddSeries,
    build_co2_ksts_fallback,
    build_corrected_gdd_series,
    build_soil_ksts_fallback,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources
from dashboard.thingsboard.hybrid_gdd_backfill import (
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

DailyKeyMeans = Mapping[str, Mapping[str, Mapping[date, float]]]


@dataclass(frozen=True)
class BlockGddPlan:
    """Telemetry records and per-series evidence ready for preview or apply.

    Attributes:
        records_by_device: Timestamp-ordered telemetry batches keyed by ThingsBoard device ID.
        series: Corrected source evidence keyed by block and curve identity.
    """

    records_by_device: dict[str, list[dict[str, Any]]]
    series: dict[str, CorrectedGddSeries]


@dataclass(frozen=True)
class _TelemetryKeys:
    """One complete ThingsBoard key family for a corrected GDD curve."""

    daily: str
    cumulative: str
    mean: str
    source: str


_AIR_KEYS = _TelemetryKeys(
    daily=DAILY_GDD_KEY,
    cumulative=CUMULATIVE_GDD_KEY,
    mean=MEAN_TEMPERATURE_KEY,
    source=TEMPERATURE_SOURCE_KEY,
)
_BLOCK_AIR_KEYS = _TelemetryKeys(
    daily=BLOCK_DAILY_GDD_KEY,
    cumulative=BLOCK_CUMULATIVE_GDD_KEY,
    mean=BLOCK_MEAN_TEMPERATURE_KEY,
    source=BLOCK_TEMPERATURE_SOURCE_KEY,
)
_SOIL_KEYS = _TelemetryKeys(
    daily=SOIL_DAILY_GDD_KEY,
    cumulative=SOIL_CUMULATIVE_GDD_KEY,
    mean=SOIL_MEAN_TEMPERATURE_KEY,
    source=SOIL_TEMPERATURE_SOURCE_KEY,
)
_BLOCK_SOIL_KEYS = _TelemetryKeys(
    daily=BLOCK_SOIL_DAILY_GDD_KEY,
    cumulative=BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    mean=BLOCK_SOIL_MEAN_TEMPERATURE_KEY,
    source=BLOCK_SOIL_TEMPERATURE_SOURCE_KEY,
)


@dataclass(frozen=True)
class _PlanInputs:
    """Shared season inputs and correction maps for every block plan.

    Attributes:
        days: Ordered vineyard-local season dates.
        daily_means: Source temperatures keyed by device, telemetry key, and date.
        ksts_temperatures: Raw KSTS temperatures retained by the numerical API.
        co2_fallback: Offset-adjusted KSTS fallback for air components.
        soil_fallback: Offset-adjusted KSTS fallback for soil components.
    """

    days: tuple[date, ...]
    daily_means: DailyKeyMeans
    ksts_temperatures: Mapping[date, float]
    co2_fallback: Mapping[date, float]
    soil_fallback: Mapping[date, float]


@dataclass
class _PlanAccumulator:
    """Collect corrected series and merge their per-device timestamp records."""

    records: dict[str, dict[int, dict[str, Any]]] = field(default_factory=dict)
    series: dict[str, CorrectedGddSeries] = field(default_factory=dict)

    def add(
        self,
        *,
        name: str,
        device_id: str,
        series: CorrectedGddSeries,
        keys: _TelemetryKeys,
    ) -> None:
        """Add one named series to its target device and telemetry key family.

        Args:
            name: Stable block/slope report identity.
            device_id: ThingsBoard device that owns the derived curve.
            series: Corrected daily points and evidence.
            keys: Complete daily, cumulative, mean, and source key family.
        """
        self.series[name] = series
        device_records = self.records.setdefault(device_id, {})
        for point in series.points:
            timestamp = telemetry_timestamp(point.day)
            record = device_records.setdefault(timestamp, {"ts": timestamp, "values": {}})
            record["values"].update(_point_values(point, keys))

    def result(self) -> BlockGddPlan:
        """Return device and timestamp ordered materialization output."""
        records_by_device = {
            device_id: [device_records[ts] for ts in sorted(device_records)]
            for device_id, device_records in sorted(self.records.items())
        }
        return BlockGddPlan(records_by_device=records_by_device, series=self.series)


def _point_values(
    point: CorrectedGddPoint,
    keys: _TelemetryKeys,
) -> dict[str, float | str]:
    """Map one corrected point onto one complete telemetry key family."""
    return {
        keys.daily: point.daily_gdd_f,
        keys.cumulative: point.cumulative_gdd_f,
        keys.mean: point.mean_temperature_c,
        keys.source: point.source,
    }


def _key_daily_means(
    daily_means: DailyKeyMeans,
    *,
    device_id: str,
    key: str,
) -> Mapping[date, float]:
    """Return one device/key daily map, using an empty map for absent telemetry."""
    return daily_means.get(device_id, {}).get(key, {})


def _add_air_series(
    accumulator: _PlanAccumulator,
    block_sources: BlockGddSources,
    inputs: _PlanInputs,
) -> dict[str, Mapping[date, float]]:
    """Build and place upslope and downslope CO2 air series for one block.

    Args:
        accumulator: Plan output under construction.
        block_sources: Exact block source assignments.
        inputs: Shared season observations and correction maps.

    Returns:
        Native air components keyed by slope for block-average composition.
    """
    components: dict[str, Mapping[date, float]] = {}
    for slope, device in (
        ("upslope", block_sources.upslope),
        ("downslope", block_sources.downslope),
    ):
        component = _key_daily_means(
            inputs.daily_means,
            device_id=device.device_id,
            key=device.keys[0],
        )
        components[slope] = component
        series = build_corrected_gdd_series(
            inputs.days,
            source_components=(component,),
            ksts_temperatures=inputs.ksts_temperatures,
            source_label="EM500-CO2",
            fallback_components=(inputs.co2_fallback,),
            fallback_source_label=KSTS_CO2_CORRECTED_SOURCE,
        )
        accumulator.add(
            name=f"{block_sources.block}:{slope}-air",
            device_id=device.device_id,
            series=series,
            keys=_AIR_KEYS,
        )
    return components


def _add_block_air_series(
    accumulator: _PlanAccumulator,
    block_sources: BlockGddSources,
    inputs: _PlanInputs,
    components: Mapping[str, Mapping[date, float]],
) -> None:
    """Build the equal-slope block air curve on the upslope CO2 device.

    Args:
        accumulator: Plan output under construction.
        block_sources: Exact block source assignments.
        inputs: Shared season observations and correction maps.
        components: Native upslope and downslope air component maps.
    """
    series = build_corrected_gdd_series(
        inputs.days,
        source_components=(components["upslope"], components["downslope"]),
        ksts_temperatures=inputs.ksts_temperatures,
        source_label="EM500-CO2",
        fallback_components=(inputs.co2_fallback, inputs.co2_fallback),
        fallback_source_label=KSTS_CO2_CORRECTED_SOURCE,
    )
    accumulator.add(
        name=f"{block_sources.block}:block-air",
        device_id=block_sources.upslope.device_id,
        series=series,
        keys=_BLOCK_AIR_KEYS,
    )


def _add_soil_series(
    accumulator: _PlanAccumulator,
    block_sources: BlockGddSources,
    inputs: _PlanInputs,
) -> dict[str, CorrectedGddSeries]:
    """Build and place upslope and downslope soil series for one block.

    Args:
        accumulator: Plan output under construction.
        block_sources: Exact block source assignments.
        inputs: Shared season observations and correction maps.

    Returns:
        Corrected soil series keyed by slope for block-average composition.
    """
    series_by_slope: dict[str, CorrectedGddSeries] = {}
    for slope, soil_device in (
        ("upslope", block_sources.upslope_soil),
        ("downslope", block_sources.downslope_soil),
    ):
        components = tuple(
            _key_daily_means(
                inputs.daily_means,
                device_id=soil_device.device_id,
                key=key,
            )
            for key in soil_device.keys
        )
        source_label = "SE0X" if soil_device.device_name.startswith("SE0X-") else "SE01"
        series = build_corrected_gdd_series(
            inputs.days,
            source_components=components,
            ksts_temperatures=inputs.ksts_temperatures,
            source_label=source_label,
            fallback_components=tuple(inputs.soil_fallback for _ in components),
            fallback_source_label=KSTS_SOIL_CORRECTED_SOURCE,
        )
        series_by_slope[slope] = series
        accumulator.add(
            name=f"{block_sources.block}:{slope}-soil",
            device_id=soil_device.device_id,
            series=series,
            keys=_SOIL_KEYS,
        )
    return series_by_slope


def _add_block_soil_series(
    accumulator: _PlanAccumulator,
    block_sources: BlockGddSources,
    inputs: _PlanInputs,
    series_by_slope: Mapping[str, CorrectedGddSeries],
) -> None:
    """Build the equal-slope block soil curve on the upslope soil device.

    Args:
        accumulator: Plan output under construction.
        block_sources: Exact block source assignments.
        inputs: Shared season observations and correction maps.
        series_by_slope: Corrected upslope and downslope soil series.
    """
    components = tuple(
        {point.day: point.mean_temperature_c for point in series_by_slope[slope].points}
        for slope in ("upslope", "downslope")
    )
    series = build_corrected_gdd_series(
        inputs.days,
        source_components=components,
        ksts_temperatures=inputs.ksts_temperatures,
        source_label="Corrected slope-soil mean",
        fallback_components=(inputs.soil_fallback, inputs.soil_fallback),
        fallback_source_label=KSTS_SOIL_CORRECTED_SOURCE,
    )
    accumulator.add(
        name=f"{block_sources.block}:block-soil",
        device_id=block_sources.upslope_soil.device_id,
        series=series,
        keys=_BLOCK_SOIL_KEYS,
    )


def build_block_gdd_plan(
    sources: Sequence[BlockGddSources],
    *,
    days: Iterable[date],
    daily_means: DailyKeyMeans,
    ksts_temperatures: Mapping[date, float],
) -> BlockGddPlan:
    """Build source-device telemetry for block, slope, and quad-soil GDD curves.

    Generic corrected air GDD fields are written to each CO2 device. The block-average air
    fields are written once to the block's upslope CO2 device, corrected soil fields are
    written to each slope's direct soil device, and the equal-slope block-soil fields are
    written to the upslope soil device. Multi-probe devices are equal-weighted before each
    slope is equal-weighted into its block.

    Args:
        sources: Exact block, slope, air, and soil source assignments.
        days: Vineyard-local dates in ascending order.
        daily_means: Source daily temperature maps by device and key.
        ksts_temperatures: Daily KSTS baseline temperatures.

    Returns:
        Deterministically ordered device records and per-series correction evidence.
    """
    inputs = _PlanInputs(
        days=tuple(days),
        daily_means=daily_means,
        ksts_temperatures=ksts_temperatures,
        co2_fallback=build_co2_ksts_fallback(ksts_temperatures),
        soil_fallback=build_soil_ksts_fallback(ksts_temperatures),
    )
    accumulator = _PlanAccumulator()
    for block_sources in sources:
        air_components = _add_air_series(accumulator, block_sources, inputs)
        _add_block_air_series(
            accumulator,
            block_sources,
            inputs,
            components=air_components,
        )
        soil_series = _add_soil_series(accumulator, block_sources, inputs)
        _add_block_soil_series(
            accumulator,
            block_sources,
            inputs,
            series_by_slope=soil_series,
        )
    return accumulator.result()


__all__ = [
    "BLOCK_CUMULATIVE_GDD_KEY",
    "BLOCK_DAILY_GDD_KEY",
    "BLOCK_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_CUMULATIVE_GDD_KEY",
    "BLOCK_SOIL_DAILY_GDD_KEY",
    "BLOCK_SOIL_MEAN_TEMPERATURE_KEY",
    "BLOCK_SOIL_TEMPERATURE_SOURCE_KEY",
    "BLOCK_TEMPERATURE_SOURCE_KEY",
    "SOIL_CUMULATIVE_GDD_KEY",
    "SOIL_DAILY_GDD_KEY",
    "SOIL_MEAN_TEMPERATURE_KEY",
    "SOIL_TEMPERATURE_SOURCE_KEY",
    "BlockGddPlan",
    "build_block_gdd_plan",
]
