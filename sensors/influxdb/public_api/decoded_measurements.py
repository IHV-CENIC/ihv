"""Select public scalar outputs from known ATMOS and matric response formats."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from sensors.influxdb.matric_response import decode_response
from sensors.influxdb.public_quality import PublicReadingQuality, matric_reading_quality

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
_ATMOS_RESPONSE = re.compile(rf"([0-9A-Za-z](?:{_SIGNED}){{17}})(?:\\[rn])*")


@dataclass(frozen=True)
class DecodedReading:
    """One accepted public scalar and its approved source-quality flags."""

    value: float
    quality: PublicReadingQuality


def source_devices(measurement: str) -> tuple[str, ...]:
    """Restrict interpretation to the deployed sensors with this response contract."""
    return (ATMOS41_DEVICE,) if measurement.startswith("atmos_") else MATRIC_DEVICES


def decode_reading(
    measurement: str, raw: str, *, device_name: str | None = None
) -> DecodedReading | None:
    """Return one finite scalar, omitting malformed packets and sensor faults.

    TEROS water potential is in kPa and temperature is in degrees Celsius.
    A fault in either TEROS field invalidates both values, matching the sink sanitizer.
    The canonical parser owns historical formats, framing and checksum validation.
    """
    payload = raw.strip()
    quality: PublicReadingQuality = {
        "response_format": None,
        "checksum_status": None,
        "potential_quality": None,
        "temperature_quality": None,
    }
    if measurement.startswith("atmos_"):
        match = _ATMOS_RESPONSE.fullmatch(payload)
        if match is None:
            return None
        value = decode_atmos41_response(match[1]).get(DECODED_FIELDS[measurement])
    else:
        reading = decode_response(raw)
        if reading is None:
            return None
        value = (
            reading.potential_kpa
            if measurement == "matric_potential_kpa"
            else reading.temperature_raw
        )
        quality = matric_reading_quality(raw, reading, device_name)
    return (
        DecodedReading(value, quality) if value is not None and math.isfinite(value) else None
    )


def decode_value(measurement: str, raw: str) -> float | None:
    """Return the scalar contract used by existing decoder consumers and audit tools."""
    reading = decode_reading(measurement, raw)
    return None if reading is None else reading.value
