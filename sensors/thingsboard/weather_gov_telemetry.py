"""Adapt Weather.gov observation properties to ThingsBoard telemetry records.

This owner validates public-source measurement bounds and preserves source timestamps. HTTP
retrieval and device-token writes remain in their direct owners.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from common.values.numeric_values import finite_float as _finite_float
from common.values.numeric_values import finite_number as _finite_number
from common.values.time_helpers import rfc3339_timestamp_ms as _rfc3339_timestamp_ms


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
    value = _finite_number(measurement.get("value"))
    if value is None:
        return None
    return _finite_float(value, minimum=minimum, maximum=maximum)


def observation_telemetry_records(
    observations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert finite Weather.gov temperature and humidity to telemetry records.

    Temperature precedes humidity when both fields pass their inclusive bounds.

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
            timestamp_ms = _rfc3339_timestamp_ms(timestamp)
        except ValueError:
            continue
        values: dict[str, float] = {}
        for source_key, target_key, minimum, maximum in (
            ("temperature", TEMPERATURE_KEY, -80, 60),
            ("relativeHumidity", HUMIDITY_KEY, 0, 100),
        ):
            measurement = _finite_measurement(
                observation.get(source_key),
                minimum=minimum,
                maximum=maximum,
            )
            if measurement is not None:
                values[target_key] = measurement
        if values:
            records.append(
                {
                    "ts": timestamp_ms,
                    "values": values,
                }
            )
    return records


__all__ = [
    "HUMIDITY_KEY",
    "TEMPERATURE_KEY",
    "observation_telemetry_records",
]
