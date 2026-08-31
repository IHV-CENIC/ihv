"""Compare PurpleAir environmental estimates with the nearby ATMOS 41 station."""

from __future__ import annotations

from typing import Any

from dashboard.purpleair import atmos41_comparison_metrics as _metric_owner
from dashboard.purpleair import atmos41_comparison_series as _series_owner
from scripts.time_helpers import utc_now_iso_offset as _utc_now_iso_offset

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
    """Build the durable raw, corrected, diurnal, and siting comparison report."""

    atmos_temperature_f = _series_owner.celsius_to_fahrenheit(atmos41_temperature_c)
    corrected_temperature = _series_owner.estimated_temperature(purpleair_temperature)
    corrected_humidity = _series_owner.estimated_humidity(purpleair_humidity)
    temperature_hourly = _metric_owner.hourly_bias(corrected_temperature, atmos_temperature_f)
    overnight_temperature = _metric_owner.metric_summary(
        _metric_owner.select_local_hours(corrected_temperature, hours=range(0, 6)),
        atmos_temperature_f,
    )
    late_afternoon_temperature = _metric_owner.metric_summary(
        _metric_owner.select_local_hours(corrected_temperature, hours=range(17, 20)),
        atmos_temperature_f,
    )
    peak_hour, peak_bias = max(
        ((int(hour), bias) for hour, bias in temperature_hourly.items()),
        key=lambda item: item[1],
    )
    extra_peak_bias = round(peak_bias - overnight_temperature["meanBias"], 3)
    return {
        "schemaVersion": 1,
        "generatedAt": _utc_now_iso_offset(),
        "window": {
            "startTimestamp": start_ts,
            "endTimestamp": end_ts,
            "intervalMs": interval_ms,
            "timezone": _metric_owner.LOCAL_TIMEZONE,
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
            "rawPurpleAirVsAtmos41": _metric_owner.metric_summary(
                purpleair_temperature,
                atmos_temperature_f,
            ),
            "estimatedPurpleAirVsAtmos41": _metric_owner.metric_summary(
                corrected_temperature,
                atmos_temperature_f,
            ),
            "estimatedOvernightVsAtmos41": overnight_temperature,
            "estimatedLateAfternoonVsAtmos41": late_afternoon_temperature,
            "estimatedHourlyMeanBias": temperature_hourly,
        },
        "humidityPct": {
            "rawPurpleAirVsAtmos41": _metric_owner.metric_summary(
                purpleair_humidity,
                atmos41_humidity,
            ),
            "estimatedPurpleAirVsAtmos41": _metric_owner.metric_summary(
                corrected_humidity,
                atmos41_humidity,
            ),
            "estimatedOvernightVsAtmos41": _metric_owner.metric_summary(
                _metric_owner.select_local_hours(corrected_humidity, hours=range(0, 6)),
                atmos41_humidity,
            ),
            "estimatedLateAfternoonVsAtmos41": _metric_owner.metric_summary(
                _metric_owner.select_local_hours(corrected_humidity, hours=range(17, 20)),
                atmos41_humidity,
            ),
            "estimatedHourlyMeanBias": _metric_owner.hourly_bias(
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
                _metric_owner.metric_summary(corrected_temperature, atmos_temperature_f)[
                    "meanAbsoluteError"
                ]
                <= TEMPERATURE_RECONCILIATION_MAE_F
            ),
            "simpleCorrectionReconcilesHumidity": (
                _metric_owner.metric_summary(corrected_humidity, atmos41_humidity)[
                    "meanAbsoluteError"
                ]
                <= HUMIDITY_RECONCILIATION_MAE_POINTS
            ),
        },
    }


__all__ = [
    "HUMIDITY_RECONCILIATION_MAE_POINTS",
    "SOLAR_SITING_DIURNAL_DELTA_F",
    "TEMPERATURE_RECONCILIATION_MAE_F",
    "build_comparison_report",
]
