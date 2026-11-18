"""Render timestamp-safe ThingsBoard and InfluxDB replay payloads."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from sensors.chirpstack.local_archive.delivery_contracts import ReplayItem
from sensors.chirpstack.dragino_history_codec import (
    DRAGINO_HISTORY_DEVICES,
    DRAGINO_HISTORY_PROFILES,
)
from sensors.influxdb.line_protocol import render_line
from common.values.numeric_values import finite_number as _finite_number


EXACT_NUMERIC_TEXT_PREFIX = "ihv_archive_exact_"


def _live_payload(item: ReplayItem) -> Mapping[str, Any]:
    """Withhold stored Dragino history from receive-time sink payloads."""

    if item.f_port == 3 and (
        item.device_profile_name in DRAGINO_HISTORY_PROFILES
        or item.device_name in DRAGINO_HISTORY_DEVICES
    ):
        return {}
    return item.object


def leading_zero_decimal_text(value: object) -> bool:
    """Identify text that ThingsBoard stores without its leading zeroes."""

    return (
        isinstance(value, str)
        and len(value) > 1
        and value.startswith("0")
        and value.isascii()
        and value.isdigit()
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

    telemetry = dict(_flatten_thingsboard("data", _live_payload(item)))
    for key, value in tuple(telemetry.items()):
        if leading_zero_decimal_text(value):
            telemetry[f"{EXACT_NUMERIC_TEXT_PREFIX}{key}"] = f"s:{value}"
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
    lines = [render_line("device_uplink", metadata_tags, metadata_fields, item.event_time_ns)]
    payload_tags = dict(base_tags)
    payload_tags["f_port"] = str(item.f_port)
    lines.extend(
        _influx_measurements(
            payload_tags,
            "device_frmpayload_data",
            _live_payload(item),
            item.event_time_ns,
        )
    )
    return ("\n".join(sorted(lines)) + "\n").encode("utf-8")


def _flatten_thingsboard(prefix: str, value: object) -> Iterable[tuple[str, Any]]:
    """Flatten one decoded payload into the flat keys ThingsBoard telemetry accepts.

    Nested objects and lists become underscore-joined keys, because ThingsBoard stores
    one scalar per key. A None value and a non-finite number are dropped rather than
    sent, since neither survives the telemetry contract.

    Args:
        prefix: Key prefix accumulated from the enclosing objects.
        value: Decoded payload fragment.

    Yields:
        Each flat key with its scalar value.
    """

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
        number = _finite_number(value)
        if number is None:
            raise ValueError(f"non-finite decoded telemetry at {prefix}")
        yield prefix, float(number)
        return
    raise ValueError(f"unsupported decoded telemetry type at {prefix}: {type(value).__name__}")


def _influx_measurements(
    tags: Mapping[str, str],
    prefix: str,
    value: object,
    timestamp_ns: int,
) -> list[str]:
    """Render one decoded payload fragment as Influx line-protocol lines.

    A nested object carrying both a latitude and a longitude becomes a location
    measurement with its geohash, so a position is queryable as a point rather than as
    two unrelated numbers.

    Args:
        tags: Device tags shared by every line.
        prefix: Measurement name prefix accumulated from the enclosing objects.
        value: Decoded payload fragment.
        timestamp_ns: Observation time in nanoseconds.

    Returns:
        The line-protocol lines this fragment produces.
    """

    if value is None:
        return []
    if isinstance(value, Mapping):
        lines: list[str] = []
        latitude = _finite_number(value.get("latitude"))
        longitude = _finite_number(value.get("longitude"))
        if latitude is not None and longitude is not None:
            lat = float(latitude)
            lon = float(longitude)
            lines.append(
                render_line(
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
        return [render_line(prefix, tags, {"value": value}, timestamp_ns)]
    if isinstance(value, int | float):
        number = _finite_number(value)
        if number is None:
            raise ValueError(f"non-finite decoded telemetry at {prefix}")
        return [render_line(prefix, tags, {"value": float(number)}, timestamp_ns)]
    raise ValueError(f"unsupported decoded telemetry type at {prefix}: {type(value).__name__}")


def _best_rx_value(
    rx_info: tuple[Mapping[str, Any], ...],
    key: str,
) -> int | float | None:
    """Take the strongest reading one key carries across every receiving gateway.

    A frame can reach several gateways, and the best signal describes the link the
    device actually achieved.

    Args:
        rx_info: Per-gateway receive metadata.
        key: Metadata key to compare, such as ``rssi`` or ``snr``.

    Returns:
        The largest finite value, or None when no gateway reported one.
    """

    numeric = [
        normalized
        for entry in rx_info
        if (normalized := _finite_number(entry.get(key))) is not None
    ]
    return max(numeric) if numeric else None


def _frequency(tx_info: Mapping[str, Any]) -> int | None:
    """Read the transmission frequency in whole hertz, or None when it is absent."""

    value = _finite_number(tx_info.get("frequency"))
    if value is None:
        return None
    return int(value)


def _geohash(latitude: float, longitude: float, precision: int = 12) -> str:
    """Encode one position as a geohash string.

    The encoding halves the longitude and latitude ranges in turn, one bit at a time,
    and emits a character for every five bits.

    Args:
        latitude: Latitude in degrees.
        longitude: Longitude in degrees.
        precision: Number of geohash characters to produce.

    Returns:
        The geohash of the requested length.
    """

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
