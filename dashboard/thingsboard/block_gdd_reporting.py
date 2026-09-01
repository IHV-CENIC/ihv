"""Assemble credential-free block growing-degree-day backfill evidence."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING, Any

from dashboard.thingsboard.block_gdd import (
    CorrectedGddSeries,
    ksts_fallback_spec,
)
from dashboard.thingsboard.gdd_daily_contract import BASE_TEMPERATURE_C, iter_dates
from scripts.summary_values import sorted_string_counts as _sorted_string_counts

if TYPE_CHECKING:
    from dashboard.thingsboard.block_gdd_materialization import BlockGddPlan
    from dashboard.thingsboard.block_gdd_sources import BlockGddSources

_CO2_KSTS_FALLBACK = ksts_fallback_spec("co2")
_SOIL_KSTS_FALLBACK = ksts_fallback_spec("soil")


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


def build_co2_coverage_report(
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


def build_block_gdd_report(
    sources: Sequence[BlockGddSources],
    daily_means: Mapping[str, Mapping[str, Mapping[date, float]]],
    ksts_temperatures: Mapping[date, float],
    plan: BlockGddPlan,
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
        "co2SourceCoverage": build_co2_coverage_report(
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


__all__ = ["build_block_gdd_report", "build_co2_coverage_report"]
