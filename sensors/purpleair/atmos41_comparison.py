"""Own complete PurpleAir/ATMOS 41 environmental comparison reports.

Exact alignment, local-hour selection, statistics, and siting assessments share
this owner. Shared series decoding and correction retain their direct owner.
Corrected summaries supply both reported measurements and their assessments.
"""

from __future__ import annotations

from datetime import datetime
import math
import statistics
from typing import Any
from zoneinfo import ZoneInfo

from sensors.purpleair import atmos41_comparison_series as _series_owner
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset

SOLAR_SITING_DIURNAL_DELTA_F = 5.0
TEMPERATURE_RECONCILIATION_MAE_F = 3.0
HUMIDITY_RECONCILIATION_MAE_POINTS = 10.0


def build_comparison_report(
    *,
    purpleair_temperature: dict[int, float],
    purpleair_humidity: dict[int, float],
    atmos41_temperature_c: dict[int, float],
    atmos41_humidity: dict[int, float],
    start_ts: int,
    end_ts: int,
    interval_ms: int,
    purpleair_device_id: str,
    atmos41_device_id: str,
) -> dict[str, Any]:
    """Build raw, corrected, local-hour, and siting comparisons without changing inputs.

    Args:
        purpleair_temperature: Raw Fahrenheit readings keyed by millisecond timestamp.
        purpleair_humidity: Raw humidity percentages keyed by millisecond timestamp.
        atmos41_temperature_c: Reference Celsius readings keyed by millisecond timestamp.
        atmos41_humidity: Reference humidity percentages keyed by millisecond timestamp.
        start_ts: Requested window start recorded in the report.
        end_ts: Requested window end recorded in the report.
        interval_ms: Source aggregation interval recorded in the report.
        purpleair_device_id: PurpleAir source device identity.
        atmos41_device_id: ATMOS 41 source device identity.

    Returns:
        Complete comparison report with unchanged thresholds and assessment fields.

    Raises:
        ValueError: If a required full or local-hour comparison has no aligned samples.
    """

    atmos_temperature_f = _series_owner.celsius_to_fahrenheit(atmos41_temperature_c)
    corrected_temperature = _series_owner.estimated_temperature(purpleair_temperature)
    corrected_humidity = _series_owner.estimated_humidity(purpleair_humidity)
    temperature_hourly = _hourly_bias(corrected_temperature, atmos_temperature_f)
    overnight_temperature = _metric_summary(
        _select_local_hours(corrected_temperature, hours=range(0, 6)),
        atmos_temperature_f,
    )
    late_afternoon_temperature = _metric_summary(
        _select_local_hours(corrected_temperature, hours=range(17, 20)),
        atmos_temperature_f,
    )
    peak_hour, peak_bias = max(
        ((int(hour), bias) for hour, bias in temperature_hourly.items()),
        key=lambda item: item[1],
    )
    extra_peak_bias = round(peak_bias - overnight_temperature["meanBias"], 3)
    generated_at = _utc_now_iso_offset()
    raw_temperature_summary = _metric_summary(purpleair_temperature, atmos_temperature_f)
    corrected_temperature_summary = _metric_summary(corrected_temperature, atmos_temperature_f)
    raw_humidity_summary = _metric_summary(purpleair_humidity, atmos41_humidity)
    corrected_humidity_summary = _metric_summary(corrected_humidity, atmos41_humidity)
    return {
        "schemaVersion": 1,
        "generatedAt": generated_at,
        "window": {
            "startTimestamp": start_ts,
            "endTimestamp": end_ts,
            "intervalMs": interval_ms,
            "timezone": _LOCAL_TIMEZONE,
        },
        "sources": {
            "purpleair": {
                "deviceId": purpleair_device_id,
                "temperatureKey": "temperatureF",
                "humidityKey": "humidityPct",
            },
            "atmos41": {
                "deviceId": atmos41_device_id,
                "temperatureKey": "airTemperature",
                "temperatureStoredUnit": "degC",
                "humidityKey": "relativeHumidity",
            },
        },
        "corrections": {
            "temperatureF": "value - 8",
            "humidityPct": "min(100, value + 4)",
        },
        "temperatureF": {
            "rawPurpleAirVsAtmos41": raw_temperature_summary,
            "estimatedPurpleAirVsAtmos41": corrected_temperature_summary,
            "estimatedOvernightVsAtmos41": overnight_temperature,
            "estimatedLateAfternoonVsAtmos41": late_afternoon_temperature,
            "estimatedHourlyMeanBias": temperature_hourly,
        },
        "humidityPct": {
            "rawPurpleAirVsAtmos41": raw_humidity_summary,
            "estimatedPurpleAirVsAtmos41": corrected_humidity_summary,
            "estimatedOvernightVsAtmos41": _metric_summary(
                _select_local_hours(corrected_humidity, hours=range(0, 6)),
                atmos41_humidity,
            ),
            "estimatedLateAfternoonVsAtmos41": _metric_summary(
                _select_local_hours(corrected_humidity, hours=range(17, 20)),
                atmos41_humidity,
            ),
            "estimatedHourlyMeanBias": _hourly_bias(
                corrected_humidity,
                atmos41_humidity,
            ),
        },
        "assessment": {
            "criteria": {
                "solarOrSitingExtraBiasF": SOLAR_SITING_DIURNAL_DELTA_F,
                "temperatureMeanAbsoluteErrorF": TEMPERATURE_RECONCILIATION_MAE_F,
                "humidityMeanAbsoluteErrorPoints": HUMIDITY_RECONCILIATION_MAE_POINTS,
            },
            "peakCorrectedTemperatureBiasLocalHour": peak_hour,
            "peakCorrectedTemperatureBiasF": peak_bias,
            "extraPeakVsOvernightTemperatureBiasF": extra_peak_bias,
            "solarOrSitingEffectLikely": extra_peak_bias >= SOLAR_SITING_DIURNAL_DELTA_F,
            "simpleCorrectionReconcilesTemperature": (
                corrected_temperature_summary["meanAbsoluteError"]
                <= TEMPERATURE_RECONCILIATION_MAE_F
            ),
            "simpleCorrectionReconcilesHumidity": (
                corrected_humidity_summary["meanAbsoluteError"]
                <= HUMIDITY_RECONCILIATION_MAE_POINTS
            ),
        },
    }


_LOCAL_TIMEZONE = "America/Los_Angeles"


def _metric_summary(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, Any]:
    """Summarize candidate-minus-reference error on exactly aligned timestamps.

    Args:
        candidate: Candidate readings keyed by millisecond timestamp.
        reference: Reference readings keyed by millisecond timestamp.

    Returns:
        Stable sample, error, correlation, and timestamp summary fields.

    Raises:
        ValueError: If the series have no exactly aligned timestamps.
    """
    timestamps = sorted(set(candidate) & set(reference))
    if not timestamps:
        raise ValueError("PurpleAir and ATMOS 41 have no aligned comparison samples")
    candidate_values = [candidate[timestamp] for timestamp in timestamps]
    reference_values = [reference[timestamp] for timestamp in timestamps]
    differences = [left - right for left, right in zip(candidate_values, reference_values)]
    correlation = (
        statistics.correlation(candidate_values, reference_values)
        if len(timestamps) > 1
        and len(set(candidate_values)) > 1
        and len(set(reference_values)) > 1
        else None
    )
    return {
        "sampleCount": len(timestamps),
        "meanBias": round(statistics.fmean(differences), 3),
        "meanAbsoluteError": round(statistics.fmean(abs(value) for value in differences), 3),
        "rootMeanSquareError": round(
            math.sqrt(statistics.fmean(value * value for value in differences)),
            3,
        ),
        "maximumAbsoluteError": round(max(abs(value) for value in differences), 3),
        "correlation": round(correlation, 4) if correlation is not None else None,
        "firstTimestamp": timestamps[0],
        "lastTimestamp": timestamps[-1],
    }


def _select_local_hours(
    values: dict[int, float],
    *,
    hours: range,
) -> dict[int, float]:
    """Select readings whose Pacific local clock hour is in ``hours``.

    Args:
        values: Readings keyed by millisecond timestamp.
        hours: Accepted local clock hours.

    Returns:
        Source readings whose converted local hour is accepted.
    """
    local = ZoneInfo(_LOCAL_TIMEZONE)
    return {
        timestamp: value
        for timestamp, value in values.items()
        if datetime.fromtimestamp(timestamp / 1000, local).hour in hours
    }


def _hourly_bias(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, float]:
    """Return mean candidate-minus-reference bias grouped by local clock hour.

    Args:
        candidate: Candidate readings keyed by millisecond timestamp.
        reference: Reference readings keyed by millisecond timestamp.

    Returns:
        Stable string-hour keys and mean biases for hours with aligned readings.
    """
    local = ZoneInfo(_LOCAL_TIMEZONE)
    by_hour: dict[int, list[float]] = {hour: [] for hour in range(24)}
    for timestamp in sorted(set(candidate) & set(reference)):
        hour = datetime.fromtimestamp(timestamp / 1000, local).hour
        by_hour[hour].append(candidate[timestamp] - reference[timestamp])
    return {
        str(hour): round(statistics.fmean(values), 3)
        for hour, values in by_hour.items()
        if values
    }


__all__ = [
    "HUMIDITY_RECONCILIATION_MAE_POINTS",
    "SOLAR_SITING_DIURNAL_DELTA_F",
    "TEMPERATURE_RECONCILIATION_MAE_F",
    "build_comparison_report",
]
