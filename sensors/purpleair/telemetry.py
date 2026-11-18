"""Normalize PurpleAir local sensor data into the canonical telemetry contract."""

from __future__ import annotations

from typing import Any

from common.values.numeric_values import finite_number as _finite_number
from common.values.text_values import nonempty_string_or_none as _nonempty_string_or_none
from sensors.purpleair.telemetry_values import parse_sensor_timestamp


_STRING_FIELDS = {
    "SensorId": "sensorId",
    "version": "firmwareVersion",
    "hardwareversion": "hardwareVersion",
    "place": "sensorPlacement",
}

_NUMERIC_FIELDS = {
    "lat": "latitude",
    "lon": "longitude",
    "current_temp_f": "temperatureF",
    "current_humidity": "humidityPct",
    "current_dewpoint_f": "dewPointF",
    "pressure": "pressureMb",
    "rssi": "wifiRssiDbm",
    "uptime": "uptimeSeconds",
    "period": "samplePeriodSeconds",
    "httpsuccess": "httpSuccessCount",
    "httpsends": "httpRequestCount",
    "pm2.5_aqi": "pm2_5AqiA",
    "pm2.5_aqi_b": "pm2_5AqiB",
    "pm1_0_cf_1": "pm1_0Cf1A",
    "pm1_0_cf_1_b": "pm1_0Cf1B",
    "pm2_5_cf_1": "pm2_5Cf1A",
    "pm2_5_cf_1_b": "pm2_5Cf1B",
    "pm10_0_cf_1": "pm10_0Cf1A",
    "pm10_0_cf_1_b": "pm10_0Cf1B",
    "pm1_0_atm": "pm1_0AtmA",
    "pm1_0_atm_b": "pm1_0AtmB",
    "pm2_5_atm": "pm2_5AtmA",
    "pm2_5_atm_b": "pm2_5AtmB",
    "pm10_0_atm": "pm10_0AtmA",
    "pm10_0_atm_b": "pm10_0AtmB",
    "p_0_3_um": "particles0_3umA",
    "p_0_3_um_b": "particles0_3umB",
    "p_0_5_um": "particles0_5umA",
    "p_0_5_um_b": "particles0_5umB",
    "p_1_0_um": "particles1_0umA",
    "p_1_0_um_b": "particles1_0umB",
    "p_2_5_um": "particles2_5umA",
    "p_2_5_um_b": "particles2_5umB",
    "p_5_0_um": "particles5_0umA",
    "p_5_0_um_b": "particles5_0umB",
    "p_10_0_um": "particles10_0umA",
    "p_10_0_um_b": "particles10_0umB",
}


def canonical_values(payload: dict[str, Any]) -> dict[str, int | float | str]:
    """Select documented PurpleAir fields and give them stable sink-safe names.

    String metadata alone is insufficient. At least one supported numeric field is required.
    """

    values: dict[str, int | float | str] = {}
    for source_key, target_key in _STRING_FIELDS.items():
        text = _nonempty_string_or_none(payload.get(source_key))
        if text is not None:
            values[target_key] = text
    for source_key, target_key in _NUMERIC_FIELDS.items():
        value = _finite_number(payload.get(source_key))
        if value is not None:
            values[target_key] = value
    if "sensorId" not in values:
        raise ValueError("PurpleAir payload requires a non-empty SensorId")
    measurement_keys = set(values).difference(_STRING_FIELDS.values())
    if not measurement_keys:
        raise ValueError("PurpleAir payload contains no supported measurements")
    return values


def telemetry_record(payload: dict[str, Any]) -> dict[str, Any]:
    """Build one timestamped telemetry record from a validated local sample."""

    timestamp = parse_sensor_timestamp(payload.get("DateTime"))
    return {
        "ts": int(timestamp.timestamp() * 1000),
        "values": canonical_values(payload),
    }


__all__ = [
    "canonical_values",
    "telemetry_record",
]
