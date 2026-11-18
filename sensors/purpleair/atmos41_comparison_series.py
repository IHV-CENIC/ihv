"""Decode and transform PurpleAir/ATMOS 41 comparison series."""

from __future__ import annotations

from common.values import numeric_values as _numeric_values
from common.io.json_helpers import required_json_container as _required_json_container


TEMPERATURE_CORRECTION_F = -8.0
HUMIDITY_CORRECTION_POINTS = 4.0


def timeseries_values(payload: object, *, key: str) -> dict[int, float]:
    """Return finite numeric values indexed by integer millisecond timestamps.

    Args:
        payload: ThingsBoard timeseries response object.
        key: Telemetry key whose timestamped rows should be decoded.

    Returns:
        Finite numeric values keyed by integer millisecond timestamp.

    Raises:
        ValueError: If the response or selected key does not have the expected shape.
    """
    payload = _required_json_container(
        payload,
        "response",
        dict,
        error_message="ThingsBoard comparison response is not an object",
    )
    rows = _required_json_container(
        payload.get(key),
        key,
        list,
        error_message=f"ThingsBoard comparison response has no {key} rows",
    )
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
        value = _numeric_values.finite_float(raw_value)
        if value is not None:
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


__all__ = [
    "HUMIDITY_CORRECTION_POINTS",
    "TEMPERATURE_CORRECTION_F",
    "celsius_to_fahrenheit",
    "estimated_humidity",
    "estimated_temperature",
    "timeseries_values",
]
