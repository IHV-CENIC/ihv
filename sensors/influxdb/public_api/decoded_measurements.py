"""Select public scalar outputs from known ATMOS and matric response formats."""

from __future__ import annotations

import math
import re

from sensors.influxdb.sensor_notebook_sources import (
    ATMOS41_DEVICE,
    ATMOS41_RAW_MEASUREMENT,
    decode_atmos41_response,
)

ATMOS_FIELDS = (
    "solar_w_m2",
    "precipitation_mm",
    "lightning_strikes",
    "strike_distance_km",
    "wind_speed_m_s",
    "wind_direction_degrees",
    "gust_speed_m_s",
    "air_temperature_c",
    "vapor_pressure_kpa",
    "atmospheric_pressure_kpa",
    "relative_humidity_percent",
    "humidity_sensor_temperature_c",
    "x_orientation_degrees",
    "y_orientation_degrees",
    "north_wind_speed_m_s",
    "east_wind_speed_m_s",
)
DECODED_FIELDS = {f"atmos_{field}": field for field in ATMOS_FIELDS}
DECODED_FIELDS.update(
    {
        "matric_potential_kpa": "matric_potential_kpa",
        "matric_temperature_c": "matric_temperature_c",
    }
)
MATRIC_DEVICES = tuple(f"SDI-12-LS-US915-{index}" for index in (1, 2, 4, 5))
RAW_MEASUREMENT = ATMOS41_RAW_MEASUREMENT
_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_SIGNED = rf"[+-]{_NUMBER}"
_ATMOS_RESPONSE = re.compile(rf"[0-9A-Za-z](?:{_SIGNED}){{17}}")
_MATRIC_PAIR = re.compile(rf"([+-]?{_NUMBER})\s+([+-]?{_NUMBER})")
_MATRIC_SDI = re.compile(rf"[0-9A-Za-z]({_SIGNED})({_SIGNED})")


def source_devices(measurement: str) -> tuple[str, ...]:
    """Restrict interpretation to the deployed sensors with this response contract."""
    return (ATMOS41_DEVICE,) if measurement.startswith("atmos_") else MATRIC_DEVICES


def decode_value(measurement: str, raw: str) -> float | None:
    """Return one finite scalar, omitting malformed packets and sensor faults.

    TEROS water potential is in kPa and temperature is in degrees Celsius.
    A fault in either TEROS field invalidates both values, matching the sink sanitizer.
    The API accepts the retained two-number form and complete signed SDI-12 responses.
    """
    payload = raw.strip()
    if measurement.startswith("atmos_"):
        if not _ATMOS_RESPONSE.fullmatch(payload):
            return None
        value = decode_atmos41_response(payload).get(DECODED_FIELDS[measurement])
    else:
        match = _MATRIC_PAIR.fullmatch(payload) or _MATRIC_SDI.fullmatch(payload)
        if match is None:
            return None
        potential, temperature = (float(item) for item in match.groups())
        if any(
            not math.isfinite(item) or item in {-9999.0, -9992.0}
            for item in (potential, temperature)
        ):
            return None
        value = potential if measurement == "matric_potential_kpa" else temperature
    return value if value is not None and math.isfinite(value) else None
