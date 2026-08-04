"""Compare PurpleAir environmental estimates with the nearby ATMOS 41 station."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import statistics
from typing import Any
from zoneinfo import ZoneInfo


TEMPERATURE_CORRECTION_F = -8.0
HUMIDITY_CORRECTION_POINTS = 4.0
LOCAL_TIMEZONE = "America/Los_Angeles"
SOLAR_SITING_DIURNAL_DELTA_F = 5.0
TEMPERATURE_RECONCILIATION_MAE_F = 3.0
HUMIDITY_RECONCILIATION_MAE_POINTS = 10.0


def timeseries_values(
    payload: object,
    *,
    key: str,
) -> dict[int, float]:
    """Return finite numeric values indexed by integer millisecond timestamps."""

    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard comparison response is not an object")
    rows = payload.get(key)
    if not isinstance(rows, list):
        raise ValueError(f"ThingsBoard comparison response has no {key} rows")
    values: dict[int, float] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        timestamp = row.get("ts")
        raw_value = row.get("value")
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            continue
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float, str)):
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            values[timestamp] = value
    return values


def estimated_temperature(values: dict[int, float]) -> dict[int, float]:
    """Apply PurpleAir's simple negative-eight-Fahrenheit ambient estimate."""

    return {timestamp: value + TEMPERATURE_CORRECTION_F for timestamp, value in values.items()}


def estimated_humidity(values: dict[int, float]) -> dict[int, float]:
    """Apply PurpleAir's simple positive-four-point humidity estimate."""

    return {
        timestamp: min(100.0, value + HUMIDITY_CORRECTION_POINTS)
        for timestamp, value in values.items()
    }


def celsius_to_fahrenheit(values: dict[int, float]) -> dict[int, float]:
    """Convert an ATMOS 41 Celsius series to Fahrenheit for direct comparison."""

    return {timestamp: value * 9 / 5 + 32 for timestamp, value in values.items()}


def metric_summary(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, Any]:
    """Summarize candidate-minus-reference error on exactly aligned timestamps."""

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
        "meanAbsoluteError": round(
            statistics.fmean(abs(value) for value in differences),
            3,
        ),
        "rootMeanSquareError": round(
            math.sqrt(statistics.fmean(value * value for value in differences)),
            3,
        ),
        "maximumAbsoluteError": round(max(abs(value) for value in differences), 3),
        "correlation": round(correlation, 4) if correlation is not None else None,
        "firstTimestamp": timestamps[0],
        "lastTimestamp": timestamps[-1],
    }


def _selected_local_hours(
    values: dict[int, float],
    *,
    hours: range,
) -> dict[int, float]:
    local = ZoneInfo(LOCAL_TIMEZONE)
    return {
        timestamp: value
        for timestamp, value in values.items()
        if datetime.fromtimestamp(timestamp / 1000, local).hour in hours
    }


def hourly_bias(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, float]:
    """Return mean candidate-minus-reference bias grouped by local clock hour."""

    local = ZoneInfo(LOCAL_TIMEZONE)
    by_hour: dict[int, list[float]] = {hour: [] for hour in range(24)}
    for timestamp in sorted(set(candidate) & set(reference)):
        hour = datetime.fromtimestamp(timestamp / 1000, local).hour
        by_hour[hour].append(candidate[timestamp] - reference[timestamp])
    return {
        str(hour): round(statistics.fmean(values), 3)
        for hour, values in by_hour.items()
        if values
    }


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
    """Build the durable raw, corrected, diurnal, and siting comparison report."""

    atmos_temperature_f = celsius_to_fahrenheit(atmos41_temperature_c)
    corrected_temperature = estimated_temperature(purpleair_temperature)
    corrected_humidity = estimated_humidity(purpleair_humidity)
    temperature_hourly = hourly_bias(corrected_temperature, atmos_temperature_f)
    overnight_temperature = metric_summary(
        _selected_local_hours(corrected_temperature, hours=range(0, 6)),
        atmos_temperature_f,
    )
    late_afternoon_temperature = metric_summary(
        _selected_local_hours(corrected_temperature, hours=range(17, 20)),
        atmos_temperature_f,
    )
    peak_hour, peak_bias = max(
        ((int(hour), bias) for hour, bias in temperature_hourly.items()),
        key=lambda item: item[1],
    )
    extra_peak_bias = round(peak_bias - overnight_temperature["meanBias"], 3)
    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "window": {
            "startTimestamp": start_ts,
            "endTimestamp": end_ts,
            "intervalMs": interval_ms,
            "timezone": LOCAL_TIMEZONE,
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
            "rawPurpleAirVsAtmos41": metric_summary(
                purpleair_temperature,
                atmos_temperature_f,
            ),
            "estimatedPurpleAirVsAtmos41": metric_summary(
                corrected_temperature,
                atmos_temperature_f,
            ),
            "estimatedOvernightVsAtmos41": overnight_temperature,
            "estimatedLateAfternoonVsAtmos41": late_afternoon_temperature,
            "estimatedHourlyMeanBias": temperature_hourly,
        },
        "humidityPct": {
            "rawPurpleAirVsAtmos41": metric_summary(
                purpleair_humidity,
                atmos41_humidity,
            ),
            "estimatedPurpleAirVsAtmos41": metric_summary(
                corrected_humidity,
                atmos41_humidity,
            ),
            "estimatedOvernightVsAtmos41": metric_summary(
                _selected_local_hours(corrected_humidity, hours=range(0, 6)),
                atmos41_humidity,
            ),
            "estimatedLateAfternoonVsAtmos41": metric_summary(
                _selected_local_hours(corrected_humidity, hours=range(17, 20)),
                atmos41_humidity,
            ),
            "estimatedHourlyMeanBias": hourly_bias(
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
                metric_summary(corrected_temperature, atmos_temperature_f)["meanAbsoluteError"]
                <= TEMPERATURE_RECONCILIATION_MAE_F
            ),
            "simpleCorrectionReconcilesHumidity": (
                metric_summary(corrected_humidity, atmos41_humidity)["meanAbsoluteError"]
                <= HUMIDITY_RECONCILIATION_MAE_POINTS
            ),
        },
    }


__all__ = [
    "HUMIDITY_CORRECTION_POINTS",
    "HUMIDITY_RECONCILIATION_MAE_POINTS",
    "LOCAL_TIMEZONE",
    "SOLAR_SITING_DIURNAL_DELTA_F",
    "TEMPERATURE_CORRECTION_F",
    "TEMPERATURE_RECONCILIATION_MAE_F",
    "build_comparison_report",
    "celsius_to_fahrenheit",
    "estimated_humidity",
    "estimated_temperature",
    "hourly_bias",
    "metric_summary",
    "timeseries_values",
]
