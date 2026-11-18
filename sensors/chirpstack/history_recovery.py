"""Build vendor history queries and decode timestamped replay payloads.

Recovered device records must retain their embedded observation timestamps.  This module is
pure: it does not enqueue downlinks or write either telemetry sink, which keeps query planning
and replay decoding deterministic and unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any

from common.values.time_helpers import (
    format_unix_timestamp_ms,
    parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc,
)
from sensors.thingsboard.apogee_uv_records import parse_uv_w_m2


class MilesightFamily(StrEnum):
    """Milesight families with checked-in, timestamp-bearing history formats."""

    EM500_CO2 = "em500-co2"
    EM500_PP = "em500-pp"


@dataclass(frozen=True)
class DownlinkQuery:
    """Represent one application downlink without network credentials."""

    f_port: int
    payload: bytes
    maximum_records: int | None


@dataclass(frozen=True)
class HistoricalRecord:
    """Represent one decoded observation at its original device timestamp."""

    timestamp_ms: int
    values: dict[str, int | float | str]


@dataclass(frozen=True)
class Sdi12HistoryEntry:
    """Keep one SDI-12 datalog entry intact until its sensor payload is decoded."""

    timestamp_ms: int
    battery_mv: int
    payload_version: int
    sensor_payload: bytes


def parse_utc_timestamp(value: str) -> int:
    """Parse an ISO-8601 value and return Unix seconds.

    Naive values are rejected so an operator cannot accidentally shift a recovery window by
    the workstation's local timezone.
    """

    return int(_parse_aware_rfc3339_utc(value).timestamp())


def format_utc_timestamp_ms(value: int | None) -> str | None:
    """Render Unix milliseconds in the UTC report timestamp format.

    Args:
        value: Unix timestamp in milliseconds, or ``None`` for absent evidence.

    Returns:
        ISO-8601 UTC text with a ``Z`` suffix, or ``None`` when no timestamp was supplied.
    """

    if value is None:
        return None
    return format_unix_timestamp_ms(value, timespec="auto")


def milesight_time_point_query(timestamp: int) -> DownlinkQuery:
    """Build the Milesight ``fd6b`` historical time-point query for FPort 85."""

    _require_uint32_timestamp(timestamp)
    return DownlinkQuery(
        f_port=85,
        payload=b"\xfd\x6b" + timestamp.to_bytes(4, "little"),
        maximum_records=1,
    )


def milesight_time_range_query(start: int, end: int) -> DownlinkQuery:
    """Build the Milesight ``fd6c`` range query, capped by firmware at 300 records."""

    _require_ordered_timestamps(start, end)
    return DownlinkQuery(
        f_port=85,
        payload=(b"\xfd\x6c" + start.to_bytes(4, "little") + end.to_bytes(4, "little")),
        maximum_records=300,
    )


def dragino_time_range_query(
    start: int, end: int, *, uplink_interval: int = 30
) -> DownlinkQuery:
    """Build a Dragino ``0x31`` datalog query using embedded UTC timestamps."""

    _require_ordered_timestamps(start, end)
    if not 5 <= uplink_interval <= 255:
        raise ValueError("Dragino replay interval must be between 5 and 255 seconds")
    return DownlinkQuery(
        f_port=2,
        payload=(
            b"\x31"
            + start.to_bytes(4, "big")
            + end.to_bytes(4, "big")
            + uplink_interval.to_bytes(1, "big")
        ),
        maximum_records=None,
    )


def dragino_uplink_interval_command(seconds: int) -> DownlinkQuery:
    """Build the documented Dragino ``0x01`` transmit-interval command."""

    if not 5 <= seconds <= 0xFFFFFF:
        raise ValueError("Dragino uplink interval must be between 5 and 16777215 seconds")
    return DownlinkQuery(
        f_port=2,
        payload=b"\x01" + seconds.to_bytes(3, "big"),
        maximum_records=None,
    )


def decode_milesight_history(
    family: MilesightFamily,
    payload: bytes,
) -> list[HistoricalRecord]:
    """Decode one or more Milesight ``20ce`` historical records."""

    record_size = 13 if family is MilesightFamily.EM500_CO2 else 8
    if not payload or len(payload) % record_size:
        raise ValueError(f"Invalid {family.value} history payload length: {len(payload)}")
    records: list[HistoricalRecord] = []
    for offset in range(0, len(payload), record_size):
        record = payload[offset : offset + record_size]
        if record[:2] != b"\x20\xce":
            raise ValueError(f"Invalid {family.value} history channel header")
        timestamp_ms = int.from_bytes(record[2:6], "little") * 1000
        if family is MilesightFamily.EM500_CO2:
            values: dict[str, int | float | str] = {
                "data_co2": int.from_bytes(record[6:8], "little"),
                "data_pressure": int.from_bytes(record[8:10], "little") / 10,
                "data_temperature": int.from_bytes(record[10:12], "little", signed=True) / 10,
                "data_humidity": record[12] / 2,
            }
        else:
            values = {"data_pressure": int.from_bytes(record[6:8], "little", signed=True)}
        records.append(HistoricalRecord(timestamp_ms=timestamp_ms, values=values))
    return records


def decode_se01_history(payload: bytes) -> list[HistoricalRecord]:
    """Decode SE01 FPort 3 records to flattened sink keys at device timestamps."""

    record_size = 11
    if not payload or len(payload) % record_size:
        raise ValueError(f"Invalid SE01 history payload length: {len(payload)}")
    records: list[HistoricalRecord] = []
    for offset in range(0, len(payload), record_size):
        record = payload[offset : offset + record_size]
        if not any(record):
            continue
        mode = (record[6] & 0x7C) >> 2
        if mode != 0:
            raise ValueError(f"Unsupported SE01 history mode: {mode}")
        timestamp = int.from_bytes(record[7:11], "big")
        if timestamp == 0:
            raise ValueError("SE01 history timestamp is zero")
        records.append(
            HistoricalRecord(
                timestamp_ms=timestamp * 1_000,
                values={
                    "data_water_SOIL": int.from_bytes(record[0:2], "big", signed=True) / 100,
                    "data_temp_SOIL": int.from_bytes(record[2:4], "big", signed=True) / 100,
                    # FPort 2 sends the same field as an unscaled conductivity value.
                    "data_conduct_SOIL": int.from_bytes(record[4:6], "big") & 0x0FFF,
                },
            )
        )
    return records


def decode_sdi12_history(payload: bytes) -> list[Sdi12HistoryEntry]:
    """Parse concatenated SDI-12 FPort 3 entries at their embedded UTC times.

    Each entry holds a four-byte Unix timestamp, one payload-length byte, two
    battery bytes, one version byte, and the sensor's opaque response. A separate
    device-specific decoder must interpret that response before writing telemetry.
    """

    if not payload:
        raise ValueError("SDI-12 history payload is empty")
    entries: list[Sdi12HistoryEntry] = []
    offset = 0
    while offset < len(payload):
        if len(payload) - offset < 5:
            raise ValueError("SDI-12 history entry has an incomplete header")
        timestamp = int.from_bytes(payload[offset : offset + 4], "big")
        length = payload[offset + 4]
        if timestamp == 0:
            raise ValueError("SDI-12 history timestamp is zero")
        if not 3 <= length <= 58:
            raise ValueError(f"Invalid SDI-12 history entry length: {length}")
        end = offset + 5 + length
        if end > len(payload):
            raise ValueError("SDI-12 history entry is truncated")
        body = payload[offset + 5 : end]
        entries.append(
            Sdi12HistoryEntry(
                timestamp_ms=timestamp * 1_000,
                battery_mv=int.from_bytes(body[:2], "big"),
                payload_version=body[2],
                sensor_payload=body[3:],
            )
        )
        offset = end
    return entries


def decode_sdi12_observation(device_name: str, entry: Sdi12HistoryEntry) -> HistoricalRecord:
    """Decode a stored SDI response using the deployed unit 4–6 profile contract.

    These three configured nodes use one `F1` command. The response length and
    payload version must match that contract before a sink receives an observation.
    """

    if device_name not in {
        "SDI-12-LS-US915-4",
        "SDI-12-LS-US915-5",
        "SDI-12-LS-US915-6",
    }:
        raise ValueError(f"Unsupported SDI-12 history device: {device_name}")
    if entry.payload_version != 1:
        raise ValueError(f"Unsupported SDI-12 history version: {entry.payload_version}")
    payload = entry.sensor_payload
    if len(payload) < 3 or payload[0] != 0xF1 or payload[1] != len(payload) - 2:
        raise ValueError("SDI-12 history response has an invalid F1 length")
    response_bytes = payload[2:]
    if any(byte not in (9, 10, 13) and not 32 <= byte <= 126 for byte in response_bytes):
        raise ValueError("SDI-12 history response has an invalid character")
    response = "".join(
        chr(byte) for byte in response_bytes if byte in (10, 13) or 32 <= byte <= 126
    )
    if not response:
        raise ValueError("SDI-12 history response is empty")
    battery_mv = entry.battery_mv & 0x7FFF
    values: dict[str, int | float | str] = {
        "data_EXTI_Trigger": "TRUE" if entry.battery_mv & 0x8000 else "FALSE",
        "data_Payver": entry.payload_version,
        "data_data_sum": response,
        "data_Node_type": "SDI12-LS",
    }
    if battery_mv != 7_200:
        values["data_BatV"] = battery_mv / 1_000
    if device_name == "SDI-12-LS-US915-6":
        uv_value = parse_uv_w_m2(response)
        if uv_value is None:
            raise ValueError("SDI-12 Apogee history has no UV-A measurement")
        values["data_uv_a_irradiance_w_m2"] = uv_value
    return HistoricalRecord(timestamp_ms=entry.timestamp_ms, values=values)


def missing_thingsboard_records(
    records: list[HistoricalRecord],
    existing: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Plan absent values and reject conflicts with stored telemetry."""

    merged: dict[int, dict[str, int | float | str]] = {}
    text_keys: dict[str, bool] = {}
    for record in records:
        target = merged.setdefault(record.timestamp_ms, {})
        for key, value in record.values.items():
            is_text = isinstance(value, str)
            if key in text_keys and text_keys[key] != is_text:
                raise ValueError(f"Mixed recovered value types for {key}")
            text_keys[key] = is_text
            if key in target and target[key] != value:
                raise ValueError(
                    f"Conflicting recovered values for {key} at {record.timestamp_ms}"
                )
            target[key] = value

    known: dict[str, dict[int, Decimal | str]] = {}
    for key, rows in existing.items():
        if key not in text_keys:
            continue
        by_timestamp: dict[int, Decimal | str] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            timestamp = row.get("ts")
            if not isinstance(timestamp, int) or isinstance(timestamp, bool):
                continue
            raw_value = row.get("value")
            if text_keys[key]:
                if not isinstance(raw_value, str):
                    raise ValueError(f"Invalid stored value for {key} at {timestamp}")
                stored_value: Decimal | str = raw_value
            else:
                try:
                    stored_value = Decimal(str(raw_value))
                except InvalidOperation as error:
                    raise ValueError(
                        f"Invalid stored value for {key} at {timestamp}"
                    ) from error
                if not stored_value.is_finite():
                    raise ValueError(f"Invalid stored value for {key} at {timestamp}")
            previous = by_timestamp.setdefault(timestamp, stored_value)
            if previous != stored_value:
                raise ValueError(f"Conflicting stored values for {key} at {timestamp}")
        known[key] = by_timestamp

    planned: list[dict[str, Any]] = []
    for timestamp_ms, recovered_values in sorted(merged.items()):
        values: dict[str, int | float | str] = {}
        for key, value in recovered_values.items():
            if isinstance(value, str):
                expected: Decimal | str = value
            else:
                expected = Decimal(str(value))
                if not expected.is_finite():
                    raise ValueError(f"Invalid recovered value for {key} at {timestamp_ms}")
            stored = known.get(key, {}).get(timestamp_ms)
            if stored is None:
                values[key] = value
            elif stored != expected:
                raise ValueError(f"Conflicting stored value for {key} at {timestamp_ms}")
        if values:
            planned.append({"ts": timestamp_ms, "values": values})
    return planned


def _require_ordered_timestamps(start: int, end: int) -> None:
    """Require a recovery window that both fits the wire format and runs forward.

    Raises:
        ValueError: If either bound is out of range, or the end precedes the start.
    """

    _require_uint32_timestamp(start)
    _require_uint32_timestamp(end)
    if end < start:
        raise ValueError("Recovery window end must not precede its start")


def _require_uint32_timestamp(value: int) -> None:
    """Require a timestamp the downlink can carry.

    The recovery command encodes each bound as an unsigned 32-bit Unix value, so a
    value outside that range would silently wrap on the device.

    Raises:
        ValueError: If the value does not fit an unsigned 32-bit integer.
    """

    if not 0 <= value <= 0xFFFFFFFF:
        raise ValueError("Recovery timestamp must fit an unsigned 32-bit Unix value")


__all__ = [
    "DownlinkQuery",
    "HistoricalRecord",
    "MilesightFamily",
    "Sdi12HistoryEntry",
    "decode_milesight_history",
    "decode_sdi12_history",
    "decode_sdi12_observation",
    "decode_se01_history",
    "dragino_time_range_query",
    "dragino_uplink_interval_command",
    "format_utc_timestamp_ms",
    "milesight_time_point_query",
    "milesight_time_range_query",
    "missing_thingsboard_records",
    "parse_utc_timestamp",
]
