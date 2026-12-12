"""Prepare corrected block GDD telemetry and matching initial evidence.

Own source placement, season input binding, coverage and correction summaries.
Numerical correction, typed record materialization, source reads, live writes and
readback verification retain their independent owners."""

from __future__ import annotations
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from sensors.thingsboard.gdd import block_materialization as _materialization
from sensors.thingsboard.gdd.block_series import (
    CorrectedGddSeries,
    build_corrected_gdd_series,
    build_ksts_fallback,
    ksts_fallback_spec,
)
from sensors.thingsboard.gdd.block_sources import BlockGddSources
from typing import Any
from sensors.thingsboard.gdd.daily_contract import BASE_TEMPERATURE_C, iter_dates
from common.values.summary_values import sorted_string_counts as _sorted_string_counts


_DailyKeyMeans = Mapping[str, Mapping[str, Mapping[date, float]]]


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
    daily_means: _DailyKeyMeans
    ksts_temperatures: Mapping[date, float]
    co2_fallback: Mapping[date, float]
    soil_fallback: Mapping[date, float]


def _key_daily_means(
    daily_means: _DailyKeyMeans,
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


def _build_block_gdd_plan(
    sources: Sequence[BlockGddSources],
    *,
    days: Iterable[date],
    daily_means: _DailyKeyMeans,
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


def _series_report(series: CorrectedGddSeries) -> dict[str, Any]:
    """Convert one corrected series into durable summary evidence."""

    points = series.points
    return {
        "records": len(points),
        "sourceCounts": _sorted_string_counts(point.source for point in points),
        "correctedDates": list(series.corrected_dates),
        "unresolvedDates": list(series.unresolved_dates),
        "latestCumulativeGdd": points[-1].cumulative_gdd_f if points else None,
    }


def _build_co2_coverage_report(
    sources: Sequence[BlockGddSources],
    daily_means: Mapping[str, Mapping[str, Mapping[date, float]]],
    *,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Describe each CO2 sensor's native start and KSTS-baseline interval explicitly.

    Args:
        sources: Exact block and slope source assignments.
        daily_means: Per-device and per-key vineyard-local daily source values.
        start_date: Inclusive first day of the report season.
        end_date: Inclusive final complete day of the report season.

    Returns:
        Stable per-slope native coverage and fallback evidence.
    """

    report_days = tuple(iter_dates(start_date, end_date))
    coverage: list[dict[str, Any]] = []
    for block in sources:
        for slope, device in (
            ("upslope", block.upslope),
            ("downslope", block.downslope),
        ):
            native_dates = set(daily_means.get(device.device_id, {}).get(device.keys[0], {}))
            native_start = min(native_dates) if native_dates else None
            native_end = max(native_dates) if native_dates else None
            baseline_dates = tuple(
                day for day in report_days if native_start is None or day < native_start
            )
            post_start_gap_dates = tuple(
                day
                for day in report_days
                if native_start is not None and day >= native_start and day not in native_dates
            )
            coverage.append(
                {
                    "block": block.block,
                    "slope": slope,
                    "device": device.device_name,
                    "deviceId": device.device_id,
                    "nativeDataStartDate": (
                        native_start.isoformat() if native_start else None
                    ),
                    "nativeDataEndDate": native_end.isoformat() if native_end else None,
                    "nativeDays": len(native_dates),
                    "preStartBaselineStartDate": (
                        baseline_dates[0].isoformat() if baseline_dates else None
                    ),
                    "preStartBaselineEndDate": (
                        baseline_dates[-1].isoformat() if baseline_dates else None
                    ),
                    "preStartBaselineDays": len(baseline_dates),
                    "postStartGapFallbackDays": len(post_start_gap_dates),
                    "fallbackSource": _CO2_KSTS_FALLBACK.source_label,
                    "fallbackOffsetC": _CO2_KSTS_FALLBACK.offset_c,
                }
            )
    return coverage


def _build_block_gdd_report(
    sources: Sequence[BlockGddSources],
    daily_means: Mapping[str, Mapping[str, Mapping[date, float]]],
    ksts_temperatures: Mapping[date, float],
    plan: _materialization.BlockGddPlan,
    *,
    start_date: date,
    end_date: date,
    apply: bool,
) -> dict[str, Any]:
    """Build the initial durable report for one materialization plan.

    Args:
        sources: Exact block and slope source assignments.
        daily_means: Per-device and per-key vineyard-local daily source values.
        ksts_temperatures: Vineyard-local KSTS daily source values.
        plan: Corrected series and per-device telemetry materialization plan.
        start_date: Inclusive first day of the report season.
        end_date: Inclusive final complete day of the report season.
        apply: Whether the caller may publish planned telemetry.

    Returns:
        Credential-free report ready for execution-state updates and persistence.
    """

    return {
        "startDate": start_date.isoformat(),
        "endDate": end_date.isoformat(),
        "daysConsidered": (end_date - start_date).days + 1,
        "baseTemperatureC": BASE_TEMPERATURE_C,
        "co2KstsOffsetC": _CO2_KSTS_FALLBACK.offset_c,
        "soilKstsOffsetC": _SOIL_KSTS_FALLBACK.offset_c,
        "blocks": [
            {
                "block": block.block,
                "upslopeDevice": block.upslope.device_name,
                "upslopeDeviceId": block.upslope.device_id,
                "downslopeDevice": block.downslope.device_name,
                "downslopeDeviceId": block.downslope.device_id,
                "upslopeSoilDevice": block.upslope_soil.device_name,
                "upslopeSoilDeviceId": block.upslope_soil.device_id,
                "downslopeSoilDevice": block.downslope_soil.device_name,
                "downslopeSoilDeviceId": block.downslope_soil.device_id,
            }
            for block in sources
        ],
        "kstsDays": len(ksts_temperatures),
        "co2SourceCoverage": _build_co2_coverage_report(
            sources,
            daily_means,
            start_date=start_date,
            end_date=end_date,
        ),
        "series": {
            name: _series_report(series) for name, series in sorted(plan.series.items())
        },
        "apply": apply,
        "writtenDevices": 0,
        "writtenRecords": 0,
        "readbackMismatches": None,
        "complete": False,
    }


__all__ = ["PreparedBlockGdd", "prepare_block_gdd"]


@dataclass(frozen=True)
class PreparedBlockGdd:
    """Bind a season's telemetry plan to its matching initial evidence.

    Attributes:
        plan: Corrected device records and series for this exact input season.
        report: Credential-free mutable evidence updated by guarded execution.
    """

    plan: _materialization.BlockGddPlan
    report: dict[str, Any]


def prepare_block_gdd(
    sources: Sequence[BlockGddSources],
    *,
    start_date: date,
    end_date: date,
    daily_means: _DailyKeyMeans,
    ksts_temperatures: Mapping[date, float],
    apply: bool,
) -> PreparedBlockGdd:
    """Prepare telemetry and initial evidence from the same inclusive season.

    Args:
        sources: Exact block, slope, air, and soil source assignments.
        start_date: Inclusive first season day, validated by the command.
        end_date: Inclusive final complete season day, validated by the command.
        daily_means: Device/key daily source temperature maps.
        ksts_temperatures: Daily KSTS baseline temperatures.
        apply: Mutation permission recorded in the initial evidence.

    Returns:
        Matching corrected telemetry and credential-free initial report. This
        preparation performs no service reads or telemetry writes.
    """
    plan = _build_block_gdd_plan(
        sources,
        days=iter_dates(start_date, end_date),
        daily_means=daily_means,
        ksts_temperatures=ksts_temperatures,
    )
    report = _build_block_gdd_report(
        sources,
        daily_means,
        ksts_temperatures,
        plan,
        start_date=start_date,
        end_date=end_date,
        apply=apply,
    )
    return PreparedBlockGdd(plan=plan, report=report)
