"""Serialize planned fleet recovery points in canonical Influx line protocol."""

from __future__ import annotations

from typing import Any, cast

from dashboard.influxdb.fleet_backfill_packets import SourceValue as _SourceValue
from dashboard.influxdb.fleet_backfill_planning import PlannedPoint
from dashboard.influxdb.line_protocol import (
    escape_measurement,
    render_field_value,
    render_tags,
)
from scripts.numeric_values import exact_int as _exact_int


NUMERIC_CANONICAL_KEYS = frozenset(
    {
        "data_Soil_dielectric_constant",
        "data_Soil_dielectric_constant1",
        "data_Soil_dielectric_constant2",
        "data_Soil_dielectric_constant3",
        "data_Soil_dielectric_constant4",
        "data_s_flag",
        "data_temp_DS18B20",
        "data_temp_SOIL",
        "data_temp_SOIL1",
        "data_temp_SOIL2",
        "data_temp_SOIL3",
        "data_temp_SOIL4",
        "data_water_SOIL",
        "data_water_SOIL1",
        "data_water_SOIL2",
        "data_water_SOIL3",
        "data_water_SOIL4",
    }
)


def _field_value(source_key: str, source: _SourceValue) -> str:
    """Render a typed ThingsBoard value using the primary Influx field contract."""

    if source_key == "f_cnt":
        if source.kind not in {"float", "integer"}:
            raise ValueError(f"frame counter used {source.kind} storage: {source.value!r}")
        number = float(cast(Any, source.value))
        integer = _exact_int(number)
        if integer is None:
            raise ValueError(f"frame counter is not an integer: {source.value!r}")
        return render_field_value(integer)
    if source_key in NUMERIC_CANONICAL_KEYS:
        if source.kind not in {"float", "integer"}:
            raise ValueError(
                f"canonical numeric field {source_key} used ThingsBoard "
                f"{source.kind} storage: {source.value!r}"
            )
        number = float(cast(Any, source.value))
        try:
            return render_field_value(number)
        except ValueError as error:
            raise ValueError(f"non-finite sensor value: {source.value!r}") from error
    if source.kind == "string":
        value = str(source.value).replace("\r", "").replace("\n", "")
        return render_field_value(value)
    if source.kind == "boolean":
        return render_field_value(bool(source.value))
    number = float(cast(Any, source.value))
    try:
        return render_field_value(number)
    except ValueError as error:
        raise ValueError(f"non-finite sensor value: {source.value!r}") from error


def line_protocol(point: PlannedPoint) -> str:
    """Build one canonical payload measurement line.

    Args:
        point: Planned payload point with typed value, tags, and nanosecond timestamp.

    Returns:
        Complete InfluxDB line-protocol row.

    Raises:
        ValueError: If a numeric field is stored with an incompatible or non-finite value.
    """

    tags = {
        "application_name": point.target.application_name,
        "dev_eui": point.target.dev_eui,
        "device_name": point.target.device_name,
        "f_port": point.f_port,
    }
    field = (
        f"f_cnt={_field_value(point.source_key, point.source_value)}"
        if point.measurement == "device_uplink"
        else f"value={_field_value(point.source_key, point.source_value)}"
    )
    return (
        f"{escape_measurement(point.measurement)},{render_tags(tags)} "
        f"{field} {point.timestamp_ns}"
    )


__all__ = ["line_protocol"]
