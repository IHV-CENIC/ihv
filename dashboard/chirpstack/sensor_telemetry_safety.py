"""Remove known invalid sensor scalars before external sink delivery."""

from __future__ import annotations

from collections.abc import Mapping
import math
import re
from typing import Any


_DRAGINO_SOIL_DEVICE = re.compile(r"^SE0[1X]-LS-\d+$")
_SDI12_DEVICE = re.compile(r"^SDI-12-LS-US915-\d+$")
_TEROS22_DEVICES = {
    "SDI-12-LS-US915-1",
    "SDI-12-LS-US915-2",
    "SDI-12-LS-US915-4",
}
_TEROS22_ERROR_CODES = (-9999.0, -9992.0)
_SOIL_MEASUREMENT_KEYS = tuple(
    f"{measurement}{suffix}"
    for suffix in ("", "1", "2", "3", "4")
    for measurement in ("water_SOIL", "temp_SOIL", "conduct_SOIL")
)


def sanitize_sensor_object(
    object_payload: Mapping[str, Any],
    *,
    device_name: str,
    f_port: int,
) -> dict[str, Any]:
    """Return one decoded object without documented unavailable/error values.

    The original archive envelope remains unchanged. This copy is used only for
    delivery to external PostgreSQL, InfluxDB, and ThingsBoard sinks.
    """

    if _SDI12_DEVICE.fullmatch(device_name) and f_port not in {2, 5, 100}:
        return {}
    sanitized = dict(object_payload)
    _sanitize_sdi12_battery(sanitized, device_name)
    _sanitize_dragino_soil(sanitized, device_name)
    _sanitize_teros22(sanitized, device_name)
    _sanitize_em500_co2(sanitized, device_name)
    _sanitize_em500_pressure(sanitized, device_name)
    return sanitized


def _sanitize_sdi12_battery(payload: dict[str, Any], device_name: str) -> None:
    """Drop the SDI-12 placeholder battery reading.

    The vendor decoder reports a fixed 7.2 volts when it has no real measurement, which
    reads downstream as a healthy battery.
    """

    if _SDI12_DEVICE.fullmatch(device_name) and _equals(payload.get("BatV"), 7.2):
        payload.pop("BatV", None)


def _sanitize_dragino_soil(payload: dict[str, Any], device_name: str) -> None:
    """Replace the Dragino soil sentinels with explicit availability flags.

    A disconnected DS18B20 probe reports 327.6, and the soil sensor reports its own
    fault flag. Both would otherwise read as valid observations, so the reading is
    removed and its availability recorded instead.
    """

    if _DRAGINO_SOIL_DEVICE.fullmatch(device_name) is None:
        return
    temperature = _number(payload.get("temp_DS18B20"))
    if temperature is not None:
        unavailable = math.isclose(temperature, 327.6, rel_tol=0.0, abs_tol=0.000001)
        if unavailable:
            payload.pop("temp_DS18B20", None)
        payload["externalTemperatureSensorAvailable"] = not unavailable
    if _equals(payload.get("s_flag"), 0):
        for key in _SOIL_MEASUREMENT_KEYS:
            payload.pop(key, None)
        payload["soilProbeAvailable"] = False
    elif any(key in payload for key in _SOIL_MEASUREMENT_KEYS):
        payload["soilProbeAvailable"] = True


def _sanitize_teros22(payload: dict[str, Any], device_name: str) -> None:
    """Drop a TEROS-22 reading pair that carries an error code.

    The probe encodes its faults as in-range numbers, so both the matric potential and
    the temperature are dropped together when either one is a fault code.
    """

    if device_name not in _TEROS22_DEVICES:
        return
    has_error = any(
        _equals(payload.get(key), sentinel)
        for key in ("matric_potential", "temp")
        for sentinel in _TEROS22_ERROR_CODES
    )
    if has_error:
        payload.pop("matric_potential", None)
        payload.pop("temp", None)
        payload["teros22MeasurementAvailable"] = False
    elif any(_number(payload.get(key)) is not None for key in ("matric_potential", "temp")):
        payload["teros22MeasurementAvailable"] = True


def _sanitize_em500_co2(payload: dict[str, Any], device_name: str) -> None:
    """Drop an EM500-CO2 reading set that carries a sensor error code.

    Each field has its own full-scale error value, and one faulty field means the whole
    measurement set is unreliable.
    """

    if not device_name.startswith("EM500-CO2"):
        return
    has_error = any(
        _equals(payload.get(key), sentinel)
        for key, sentinel in (
            ("co2", 65535),
            ("pressure", 6553.5),
            ("humidity", 127.5),
        )
    )
    measurements = ("co2", "pressure", "temperature", "humidity")
    if has_error:
        for key in measurements:
            payload.pop(key, None)
        payload["em500Co2MeasurementAvailable"] = False
    elif any(key in payload for key in measurements):
        payload["em500Co2MeasurementAvailable"] = True


def _sanitize_em500_pressure(payload: dict[str, Any], device_name: str) -> None:
    """Drop an EM500-PP pressure reading that carries a sensor error code."""

    if not device_name.startswith("EM500-PP"):
        return
    pressure = payload.get("pressure")
    if _equals(pressure, 65535) or _equals(pressure, 65533):
        payload.pop("pressure", None)
        payload["em500PressureMeasurementAvailable"] = False
    elif _number(pressure) is not None:
        payload["em500PressureMeasurementAvailable"] = True


def _equals(value: object, expected: float) -> bool:
    """Compare one payload value against a sentinel with a tight tolerance.

    The comparison is approximate because a sentinel arrives as a decoded float, and an
    exact equality test would miss it after a scaling division.
    """

    number = _number(value)
    return number is not None and math.isclose(
        number,
        expected,
        rel_tol=0.0,
        abs_tol=0.000001,
    )


def _number(value: object) -> float | None:
    """Read one payload value as a float, or None when it is not numeric.

    A boolean is rejected even though Python treats it as a number, because a boolean
    field is never a sensor reading.
    """

    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


__all__ = ["sanitize_sensor_object"]
