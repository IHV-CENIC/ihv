"""Normalize PurpleAir local/API data into the canonical telemetry contract."""

from __future__ import annotations

import math
from typing import Any

from dashboard.purpleair.source import parse_sensor_timestamp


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

_API_STRING_FIELDS = {
    "firmware_version": "firmwareVersion",
    "hardware": "detectedHardware",
    "name": "sensorName",
}

_API_NUMERIC_FIELDS = {
    "confidence": "confidencePct",
    "channel_flags": "channelFlags",
    "channel_state": "channelState",
    "temperature": "temperatureF",
    "humidity": "humidityPct",
    "pressure": "pressureMb",
    "rssi": "wifiRssiDbm",
    "pm1.0_cf_1_a": "pm1_0Cf1A",
    "pm1.0_cf_1_b": "pm1_0Cf1B",
    "pm2.5_cf_1_a": "pm2_5Cf1A",
    "pm2.5_cf_1_b": "pm2_5Cf1B",
    "pm10.0_cf_1_a": "pm10_0Cf1A",
    "pm10.0_cf_1_b": "pm10_0Cf1B",
    "pm1.0_atm_a": "pm1_0AtmA",
    "pm1.0_atm_b": "pm1_0AtmB",
    "pm2.5_atm_a": "pm2_5AtmA",
    "pm2.5_atm_b": "pm2_5AtmB",
    "pm10.0_atm_a": "pm10_0AtmA",
    "pm10.0_atm_b": "pm10_0AtmB",
}

_INTEGER_API_VALUES = {"channelFlags", "channelState", "confidencePct"}


def _finite_number(value: object) -> int | float | None:
    """Return a finite non-boolean number or ``None`` for an unusable sample field."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


def canonical_values(payload: dict[str, Any]) -> dict[str, int | float | str]:
    """Select documented PurpleAir fields and give them stable sink-safe names."""

    values: dict[str, int | float | str] = {}
    for source_key, target_key in _STRING_FIELDS.items():
        value = payload.get(source_key)
        if isinstance(value, str) and value.strip():
            values[target_key] = value.strip()
    for source_key, target_key in _NUMERIC_FIELDS.items():
        value = _finite_number(payload.get(source_key))
        if value is not None:
            values[target_key] = value
    if "sensorId" not in values:
        raise ValueError("PurpleAir payload requires a non-empty SensorId")
    measurement_keys = set(values) - {
        "firmwareVersion",
        "hardwareVersion",
        "sensorId",
        "sensorPlacement",
    }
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


def api_telemetry_record(sensor: dict[str, Any]) -> dict[str, Any]:
    """Build the canonical record returned by the real-time PurpleAir API."""

    sensor_index = sensor.get("sensor_index")
    last_seen = sensor.get("last_seen")
    if isinstance(sensor_index, bool) or not isinstance(sensor_index, int):
        raise ValueError("PurpleAir API sample requires an integer sensor_index")
    if isinstance(last_seen, bool) or not isinstance(last_seen, int) or last_seen < 0:
        raise ValueError("PurpleAir API sample requires a non-negative integer last_seen")
    values: dict[str, int | float | str] = {"sensorIndex": str(sensor_index)}
    for source_key, target_key in _API_STRING_FIELDS.items():
        value = sensor.get(source_key)
        if isinstance(value, str) and value.strip():
            values[target_key] = value.strip()
    for source_key, target_key in _API_NUMERIC_FIELDS.items():
        value = _finite_number(sensor.get(source_key))
        if value is not None:
            values[target_key] = (
                int(value) if target_key in _INTEGER_API_VALUES else float(value)
            )
    uptime_minutes = _finite_number(sensor.get("uptime"))
    if uptime_minutes is not None:
        values["uptimeSeconds"] = int(round(uptime_minutes * 60))
    location_type = sensor.get("location_type")
    if location_type == 0:
        values["sensorPlacement"] = "outside"
    elif location_type == 1:
        values["sensorPlacement"] = "inside"
    if len(values) == 1:
        raise ValueError("PurpleAir API sample contains no supported measurements")
    return {"ts": last_seen * 1000, "values": values}


def historical_telemetry_record(
    row: dict[str, Any],
    *,
    sensor_index: int,
    average_minutes: int,
) -> dict[str, Any]:
    """Build one canonical record from a PurpleAir historical API row."""

    timestamp = row.get("time_stamp")
    if isinstance(timestamp, bool) or not isinstance(timestamp, int) or timestamp < 0:
        raise ValueError("PurpleAir history row requires a non-negative integer time_stamp")
    if sensor_index < 0:
        raise ValueError("PurpleAir history requires a non-negative sensor index")
    if average_minutes < 1:
        raise ValueError("PurpleAir history requires a positive average")
    values: dict[str, int | float | str] = {
        "sensorIndex": str(sensor_index),
        "sampleAverageMinutes": average_minutes,
    }
    for source_key, target_key in _API_NUMERIC_FIELDS.items():
        value = _finite_number(row.get(source_key))
        if value is not None:
            values[target_key] = (
                int(value) if target_key in _INTEGER_API_VALUES else float(value)
            )
    uptime_minutes = _finite_number(row.get("uptime"))
    if uptime_minutes is not None:
        values["uptimeSeconds"] = int(round(uptime_minutes * 60))
    if len(values) == 2:
        raise ValueError("PurpleAir history row contains no supported measurements")
    return {"ts": timestamp * 1000, "values": values}


__all__ = [
    "api_telemetry_record",
    "canonical_values",
    "historical_telemetry_record",
    "telemetry_record",
]
