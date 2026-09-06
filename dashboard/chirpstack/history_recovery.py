"""Build vendor history queries and decode timestamped replay payloads.

Recovered device records must retain their embedded observation timestamps.  This module is
pure: it does not enqueue downlinks or write either telemetry sink, which keeps query planning
and replay decoding deterministic and unit-testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from scripts.time_helpers import (
    format_unix_timestamp_ms,
    parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc,
)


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
    values: dict[str, int | float]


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
            values: dict[str, int | float] = {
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
    """Decode SE01 FPort 3 records at their embedded observation timestamps."""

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
                    "water_SOIL": int.from_bytes(record[0:2], "big", signed=True) / 100,
                    "temp_SOIL": int.from_bytes(record[2:4], "big", signed=True) / 100,
                    "conduct_SOIL": (int.from_bytes(record[4:6], "big") & 0x0FFF) / 10,
                },
            )
        )
    return records


def missing_thingsboard_records(
    records: list[HistoricalRecord],
    existing: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Return timestamped ThingsBoard writes containing only absent key/timestamp pairs."""

    known = {
        key: {
            row.get("ts")
            for row in rows
            if isinstance(row, dict) and isinstance(row.get("ts"), int)
        }
        for key, rows in existing.items()
    }
    merged: dict[int, dict[str, int | float]] = {}
    for record in records:
        target = merged.setdefault(record.timestamp_ms, {})
        for key, value in record.values.items():
            if key in target and target[key] != value:
                raise ValueError(
                    f"Conflicting recovered values for {key} at {record.timestamp_ms}"
                )
            target[key] = value

    planned: list[dict[str, Any]] = []
    for timestamp_ms, recovered_values in sorted(merged.items()):
        values = {
            key: value
            for key, value in recovered_values.items()
            if timestamp_ms not in known.get(key, set())
        }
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
    "decode_milesight_history",
    "decode_se01_history",
    "dragino_time_range_query",
    "dragino_uplink_interval_command",
    "format_utc_timestamp_ms",
    "milesight_time_point_query",
    "milesight_time_range_query",
    "missing_thingsboard_records",
    "parse_utc_timestamp",
]
