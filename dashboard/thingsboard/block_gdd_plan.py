"""Compose corrected block-GDD series into per-device telemetry records.

This module owns block and slope source placement plus series report identities. The numerical
correction policy remains in :mod:`dashboard.thingsboard.block_gdd`; telemetry key families,
record merging, and deterministic ordering live in
:mod:`dashboard.thingsboard.block_gdd_materialization`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from dashboard.thingsboard import block_gdd_materialization as _materialization
from dashboard.thingsboard.block_gdd import (
    CorrectedGddSeries,
    build_corrected_gdd_series,
    build_ksts_fallback,
    ksts_fallback_spec,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources

DailyKeyMeans = Mapping[str, Mapping[str, Mapping[date, float]]]
_CO2_KSTS_FALLBACK = ksts_fallback_spec("co2")
_SOIL_KSTS_FALLBACK = ksts_fallback_spec("soil")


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


def _key_daily_means(
    daily_means: DailyKeyMeans,
    *,
    device_id: str,
    key: str,
) -> Mapping[date, float]:
    """Return one device/key daily map, using an empty map for absent telemetry."""
    return daily_means.get(device_id, {}).get(key, {})


def _add_air_series(
    accumulator: _materialization.BlockGddMaterializer,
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
            fallback_source_label=_CO2_KSTS_FALLBACK.source_label,
        )
        accumulator.add_series(
            kind="slope-air",
            name=f"{block_sources.block}:{slope}-air",
            device_id=device.device_id,
            series=series,
        )
    return components


def _add_block_air_series(
    accumulator: _materialization.BlockGddMaterializer,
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
        fallback_source_label=_CO2_KSTS_FALLBACK.source_label,
    )
    accumulator.add_series(
        kind="block-air",
        name=f"{block_sources.block}:block-air",
        device_id=block_sources.upslope.device_id,
        series=series,
    )


def _add_soil_series(
    accumulator: _materialization.BlockGddMaterializer,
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
            fallback_source_label=_SOIL_KSTS_FALLBACK.source_label,
        )
        series_by_slope[slope] = series
        accumulator.add_series(
            kind="slope-soil",
            name=f"{block_sources.block}:{slope}-soil",
            device_id=soil_device.device_id,
            series=series,
        )
    return series_by_slope


def _add_block_soil_series(
    accumulator: _materialization.BlockGddMaterializer,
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
        fallback_source_label=_SOIL_KSTS_FALLBACK.source_label,
    )
    accumulator.add_series(
        kind="block-soil",
        name=f"{block_sources.block}:block-soil",
        device_id=block_sources.upslope_soil.device_id,
        series=series,
    )


def build_block_gdd_plan(
    sources: Sequence[BlockGddSources],
    *,
    days: Iterable[date],
    daily_means: DailyKeyMeans,
    ksts_temperatures: Mapping[date, float],
) -> _materialization.BlockGddPlan:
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
        co2_fallback=build_ksts_fallback(ksts_temperatures, kind="co2"),
        soil_fallback=build_ksts_fallback(ksts_temperatures, kind="soil"),
    )
    accumulator = _materialization.BlockGddMaterializer()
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


__all__ = ["build_block_gdd_plan"]
