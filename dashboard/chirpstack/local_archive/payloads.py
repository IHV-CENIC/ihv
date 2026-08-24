"""Render timestamp-safe ThingsBoard and InfluxDB replay payloads."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import math
from typing import Any, TypeGuard

from dashboard.chirpstack.local_archive.delivery_contracts import ReplayItem
from dashboard.influxdb.line_protocol import (
    escape_measurement,
    render_field_value,
    render_tags,
)


def thingsboard_attributes(item: ReplayItem) -> dict[str, str]:
    """Return the same stable device attributes as ChirpStack's native integration."""

    return {
        **dict(item.tags),
        "application_name": item.application_name,
        "application_id": str(item.application_id),
        "device_name": item.device_name,
        "dev_eui": item.dev_eui,
    }


def thingsboard_telemetry(item: ReplayItem) -> list[dict[str, Any]]:
    """Return one timestamped ThingsBoard record using the original receive time."""

    telemetry = dict(_flatten_thingsboard("data", item.object))
    telemetry.update(
        {
            "f_port": item.f_port,
            "f_cnt": item.f_cnt,
            "dr": item.dr,
        }
    )
    for key in ("rssi", "snr"):
        value = _best_rx_value(item.rx_info, key)
        if value is not None:
            telemetry[key] = value
    return [{"ts": item.event_time_ns // 1_000_000, "values": telemetry}]


def influx_line_protocol(item: ReplayItem) -> bytes:
    """Render ChirpStack-compatible measurements with an explicit nanosecond timestamp."""

    base_tags = {
        **{str(key): str(value) for key, value in item.tags.items()},
        "application_name": item.application_name,
        "device_name": item.device_name,
        "dev_eui": item.dev_eui,
    }
    metadata_tags = dict(base_tags)
    frequency = _frequency(item.tx_info)
    if frequency is not None:
        metadata_tags["frequency"] = str(frequency)
    metadata_tags["dr"] = str(item.dr)
    metadata_fields: dict[str, object] = {"value": 1, "f_cnt": item.f_cnt}
    rssi = _best_rx_value(item.rx_info, "rssi")
    snr = _best_rx_value(item.rx_info, "snr")
    if rssi is not None:
        metadata_fields["rssi"] = int(rssi)
    if snr is not None:
        metadata_fields["snr"] = float(snr)
    lines = [_line("device_uplink", metadata_tags, metadata_fields, item.event_time_ns)]
    payload_tags = dict(base_tags)
    payload_tags["f_port"] = str(item.f_port)
    lines.extend(
        _influx_measurements(
            payload_tags,
            "device_frmpayload_data",
            item.object,
            item.event_time_ns,
        )
    )
    return ("\n".join(sorted(lines)) + "\n").encode("utf-8")


def _flatten_thingsboard(prefix: str, value: object) -> Iterable[tuple[str, Any]]:
    if value is None:
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            yield from _flatten_thingsboard(f"{prefix}_{key}", nested)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            yield from _flatten_thingsboard(f"{prefix}_{index}", nested)
        return
    if isinstance(value, bool | str):
        yield prefix, value
        return
    if isinstance(value, int | float):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite decoded telemetry at {prefix}")
        yield prefix, number
        return
    raise ValueError(f"unsupported decoded telemetry type at {prefix}: {type(value).__name__}")


def _influx_measurements(
    tags: Mapping[str, str],
    prefix: str,
    value: object,
    timestamp_ns: int,
) -> list[str]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        lines: list[str] = []
        latitude = value.get("latitude")
        longitude = value.get("longitude")
        if _finite_number(latitude) and _finite_number(longitude):
            lat = float(latitude)
            lon = float(longitude)
            lines.append(
                _line(
                    f"{prefix}_location",
                    tags,
                    {
                        "latitude": lat,
                        "longitude": lon,
                        "geohash": _geohash(lat, lon),
                    },
                    timestamp_ns,
                )
            )
        for key, nested in value.items():
            if key in {"latitude", "longitude"}:
                continue
            lines.extend(_influx_measurements(tags, f"{prefix}_{key}", nested, timestamp_ns))
        return lines
    if isinstance(value, list):
        lines = []
        for index, nested in enumerate(value):
            lines.extend(_influx_measurements(tags, f"{prefix}_{index}", nested, timestamp_ns))
        return lines
    if isinstance(value, bool | str):
        return [_line(prefix, tags, {"value": value}, timestamp_ns)]
    if isinstance(value, int | float):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite decoded telemetry at {prefix}")
        return [_line(prefix, tags, {"value": number}, timestamp_ns)]
    raise ValueError(f"unsupported decoded telemetry type at {prefix}: {type(value).__name__}")


def _line(
    measurement: str,
    tags: Mapping[str, str],
    fields: Mapping[str, object],
    timestamp_ns: int,
) -> str:
    rendered_tags = render_tags(dict(sorted(tags.items())))
    rendered_fields = ",".join(
        f"{key}={render_field_value(value)}" for key, value in sorted(fields.items())
    )
    return (
        f"{escape_measurement(measurement)},{rendered_tags} {rendered_fields} {timestamp_ns}"
    )


def _best_rx_value(
    rx_info: tuple[Mapping[str, Any], ...],
    key: str,
) -> int | float | None:
    values = [entry.get(key) for entry in rx_info]
    numeric = [
        value
        for value in values
        if isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    ]
    return max(numeric) if numeric else None


def _frequency(tx_info: Mapping[str, Any]) -> int | None:
    value = tx_info.get("frequency")
    if not _finite_number(value):
        return None
    return int(value)


def _finite_number(value: object) -> TypeGuard[int | float]:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _geohash(latitude: float, longitude: float, precision: int = 12) -> str:
    alphabet = "0123456789bcdefghjkmnpqrstuvwxyz"
    lat_range = [-90.0, 90.0]
    lon_range = [-180.0, 180.0]
    bits = (16, 8, 4, 2, 1)
    result: list[str] = []
    bit_index = 0
    character = 0
    even = True
    while len(result) < precision:
        bounds = lon_range if even else lat_range
        value = longitude if even else latitude
        midpoint = sum(bounds) / 2
        if value >= midpoint:
            character |= bits[bit_index]
            bounds[0] = midpoint
        else:
            bounds[1] = midpoint
        even = not even
        if bit_index < 4:
            bit_index += 1
        else:
            result.append(alphabet[character])
            bit_index = 0
            character = 0
    return "".join(result)


__all__ = [
    "influx_line_protocol",
    "thingsboard_attributes",
    "thingsboard_telemetry",
]
