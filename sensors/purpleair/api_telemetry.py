"""Normalize real-time and historical PurpleAir API telemetry records.

Field mappings stay source-specific. Shared text helpers reject non-string values and trim
accepted strings for both local and API telemetry.
"""

from __future__ import annotations

from typing import Any

import sensors.purpleair.telemetry_values as _telemetry_values
from common.values.numeric_values import finite_number as _finite_number
from common.values.text_values import nonempty_string_or_none as _nonempty_string_or_none


_STRING_FIELDS = {
    "firmware_version": "firmwareVersion",
    "hardware": "detectedHardware",
    "name": "sensorName",
}

_NUMERIC_FIELDS = {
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

_INTEGER_VALUES = {"channelFlags", "channelState", "confidencePct"}


def api_telemetry_record(sensor: dict[str, Any]) -> dict[str, Any]:
    """Build the canonical record returned by the real-time PurpleAir API.

    Args:
        sensor: PurpleAir API sensor object.

    Returns:
        Canonical millisecond timestamp and normalized telemetry values.

    Raises:
        ValueError: If identity, timestamp, or supported measurement evidence is absent.
    """

    sensor_index = _sensor_index(sensor.get("sensor_index"))
    last_seen = _telemetry_values.required_nonnegative_integer(
        sensor.get("last_seen"),
        error_message="PurpleAir API sample requires a non-negative integer last_seen",
    )
    values: dict[str, int | float | str] = {
        "sensorIndex": str(sensor_index),
        **_string_values(sensor),
        **_numeric_values(sensor),
        **_uptime_value(sensor, seconds_per_unit=60),
    }
    placement = _sensor_placement(sensor.get("location_type"))
    if placement is not None:
        values["sensorPlacement"] = placement
    if len(values) == 1:
        raise ValueError("PurpleAir API sample contains no supported measurements")
    return {"ts": last_seen * 1000, "values": values}


def historical_telemetry_record(
    row: dict[str, Any],
    *,
    sensor_index: int,
    average_minutes: int,
) -> dict[str, Any]:
    """Build one canonical record from a PurpleAir historical API row.

    Args:
        row: Historical API row containing a source timestamp and measurements.
        sensor_index: PurpleAir sensor identity associated with the history request.
        average_minutes: Aggregation resolution of the history request.

    Returns:
        Canonical millisecond timestamp and normalized telemetry values.

    Raises:
        ValueError: If timestamp, identity, average, or measurement evidence is invalid.
    """

    timestamp = _telemetry_values.required_nonnegative_integer(
        row.get("time_stamp"),
        error_message="PurpleAir history row requires a non-negative integer time_stamp",
    )
    if sensor_index < 0:
        raise ValueError("PurpleAir history requires a non-negative sensor index")
    if average_minutes < 1:
        raise ValueError("PurpleAir history requires a positive average")
    values: dict[str, int | float | str] = {
        "sensorIndex": str(sensor_index),
        "sampleAverageMinutes": average_minutes,
        **_numeric_values(row),
        **_uptime_value(row, seconds_per_unit=1),
    }
    if len(values) == 2:
        raise ValueError("PurpleAir history row contains no supported measurements")
    return {"ts": timestamp * 1000, "values": values}


def _sensor_index(value: object) -> int:
    """Return a validated real-time API sensor index."""

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("PurpleAir API sample requires an integer sensor_index")
    return value


def _string_values(payload: dict[str, Any]) -> dict[str, str]:
    """Normalize supported non-empty real-time API strings."""

    values: dict[str, str] = {}
    for source_key, target_key in _STRING_FIELDS.items():
        text = _nonempty_string_or_none(payload.get(source_key))
        if text is not None:
            values[target_key] = text
    return values


def _numeric_values(payload: dict[str, Any]) -> dict[str, int | float]:
    """Normalize supported API numbers with stable sink types."""

    values: dict[str, int | float] = {}
    for source_key, target_key in _NUMERIC_FIELDS.items():
        value = _finite_number(payload.get(source_key))
        if value is not None:
            values[target_key] = int(value) if target_key in _INTEGER_VALUES else float(value)
    return values


def _uptime_value(payload: dict[str, Any], *, seconds_per_unit: int) -> dict[str, int]:
    """Normalize finite uptime with the caller's endpoint-specific unit scale."""

    uptime = _finite_number(payload.get("uptime"))
    if uptime is None:
        return {}
    return {"uptimeSeconds": int(round(uptime * seconds_per_unit))}


def _sensor_placement(location_type: object) -> str | None:
    """Translate PurpleAir's numeric placement enum when recognized."""

    if location_type == 0:
        return "outside"
    if location_type == 1:
        return "inside"
    return None


__all__ = ["api_telemetry_record", "historical_telemetry_record"]
