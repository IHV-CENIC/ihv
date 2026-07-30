"""Adapt Weather.gov observation properties to ThingsBoard telemetry records.

This owner validates public-source measurement bounds and preserves source timestamps. HTTP
retrieval and device-token writes remain in their direct owners.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
import math
from typing import Any


TEMPERATURE_KEY = "airTemperature"
HUMIDITY_KEY = "relativeHumidity"


def _finite_measurement(
    measurement: object,
    *,
    minimum: float,
    maximum: float,
) -> float | None:
    """Return a finite bounded Weather.gov measurement value.

    Args:
        measurement: Candidate Weather.gov quantified-value object.
        minimum: Inclusive lower bound.
        maximum: Inclusive upper bound.

    Returns:
        Normalized float, or ``None`` when the measurement is absent, nonnumeric, nonfinite,
        or outside the accepted range.
    """

    if not isinstance(measurement, dict):
        return None
    value = measurement.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    normalized = float(value)
    if not math.isfinite(normalized) or not minimum <= normalized <= maximum:
        return None
    return normalized


def observation_telemetry_records(
    observations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert finite Weather.gov temperature and humidity to telemetry records.

    Args:
        observations: Weather.gov observation property dictionaries.

    Returns:
        Timestamped ThingsBoard-compatible records containing only bounded finite fields.
    """

    records: list[dict[str, Any]] = []
    for observation in observations:
        timestamp = observation.get("timestamp")
        if not isinstance(timestamp, str):
            continue
        try:
            observed_at = datetime.fromisoformat(timestamp)
        except ValueError:
            continue
        if observed_at.tzinfo is None:
            continue
        values: dict[str, float] = {}
        temperature = _finite_measurement(
            observation.get("temperature"),
            minimum=-80,
            maximum=60,
        )
        if temperature is not None:
            values[TEMPERATURE_KEY] = temperature
        humidity = _finite_measurement(
            observation.get("relativeHumidity"),
            minimum=0,
            maximum=100,
        )
        if humidity is not None:
            values[HUMIDITY_KEY] = humidity
        if values:
            records.append(
                {
                    "ts": int(observed_at.timestamp() * 1000),
                    "values": values,
                }
            )
    return records


__all__ = [
    "HUMIDITY_KEY",
    "TEMPERATURE_KEY",
    "observation_telemetry_records",
]
