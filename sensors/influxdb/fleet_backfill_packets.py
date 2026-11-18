"""Project typed ThingsBoard rows into canonical fleet source packets."""

from __future__ import annotations

from typing import Any, cast

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from common.values.numeric_values import exact_int as _exact_int


@dataclass(frozen=True)
class ChirpStackTarget:
    """Identify one canonical ChirpStack device and its application.

    Attributes:
        application_name: ChirpStack application tag emitted to InfluxDB.
        device_name: Canonical device name shared across the sinks.
        dev_eui: Lowercase or uppercase DevEUI used to match retained sources.
    """

    application_name: str
    device_name: str
    dev_eui: str


@dataclass(frozen=True)
class SourceValue:
    """Preserve a typed ThingsBoard database value for line protocol.

    Attributes:
        value: Value retained in the populated ThingsBoard telemetry column.
        kind: Storage column kind: ``float``, ``integer``, ``string``, or ``boolean``.
    """

    value: object
    kind: str


@dataclass(frozen=True)
class SourcePacket:
    """Hold retained payload fields belonging to one ThingsBoard uplink.

    Attributes:
        target: Canonical device/application identity.
        timestamp_ms: Retained ThingsBoard timestamp in Unix milliseconds.
        frame_counter: Exact LoRaWAN frame counter used for sink correlation.
        f_port: Canonical string representation of the uplink FPort.
        fields: Typed ``data_*`` telemetry keyed by source name.
    """

    target: ChirpStackTarget
    timestamp_ms: int
    frame_counter: int
    f_port: str
    fields: Mapping[str, SourceValue]


def source_value_from_columns(columns: Sequence[object]) -> SourceValue | None:
    """Return the single populated ThingsBoard value column and its storage type.

    Args:
        columns: Values ordered as float, integer, string, and boolean storage columns.

    Returns:
        The typed value, or ``None`` unless exactly one storage column is populated.
    """

    populated = [
        (kind, value)
        for kind, value in zip(("float", "integer", "string", "boolean"), columns)
        if value is not None
    ]
    if len(populated) != 1:
        return None
    kind, value = populated[0]
    return SourceValue(value=value, kind=kind)


def integer_value(value: SourceValue) -> int:
    """Convert a numeric ThingsBoard value to an exact integer.

    Args:
        value: Typed ThingsBoard value expected to represent an integer.

    Returns:
        Exact integer value.

    Raises:
        ValueError: If the value is non-finite or has a fractional component.
    """

    number = float(cast(Any, value.value))
    integer = _exact_int(number)
    if integer is None:
        raise ValueError(f"expected integer telemetry, found {value.value!r}")
    return integer


def port_value(value: SourceValue) -> str:
    """Render an FPort without a spurious decimal suffix.

    Args:
        value: Typed ThingsBoard FPort value.

    Returns:
        Canonical string form used by the Influx tag contract.

    Raises:
        ValueError: If numeric storage does not contain an exact integer.
    """

    if value.kind in {"float", "integer"}:
        return str(integer_value(value))
    return str(value.value)


def build_packets(
    target: ChirpStackTarget,
    rows: Iterable[tuple[str, int, object, object, object, object]],
) -> tuple[list[SourcePacket], dict[str, int]]:
    """Group typed ThingsBoard rows into complete, counter-bearing payload packets.

    Args:
        target: Canonical identity assigned to the source rows.
        rows: Key, timestamp, and four typed value columns from ThingsBoard.

    Returns:
        Complete source packets and source-quality counters.

    Raises:
        ValueError: If a timestamp contains the same telemetry key twice or a counter is not an
            exact integer.
    """

    grouped: dict[int, dict[str, SourceValue]] = defaultdict(dict)
    stats: dict[str, int] = defaultdict(int)
    for key, timestamp_ms, dbl_v, long_v, str_v, bool_v in rows:
        value = source_value_from_columns((dbl_v, long_v, str_v, bool_v))
        if value is None:
            stats["malformed_source_rows"] += 1
            continue
        if key in grouped[timestamp_ms]:
            raise ValueError(f"duplicate ThingsBoard key {key} at {timestamp_ms}")
        grouped[timestamp_ms][key] = value

    packets: list[SourcePacket] = []
    for timestamp_ms, values in sorted(grouped.items()):
        fields: dict[str, SourceValue] = {}
        for key, value in values.items():
            if not key.startswith("data_"):
                continue
            canonical_key = "data_data_sum" if key == "data_sum" else key
            existing = fields.get(canonical_key)
            if existing is not None and existing != value:
                raise ValueError(
                    f"conflicting ThingsBoard aliases for {canonical_key} at {timestamp_ms}"
                )
            fields[canonical_key] = value
        if not fields:
            continue
        if "f_cnt" not in values:
            stats["payload_timestamps_without_frame_counter"] += 1
            continue
        if "f_port" not in values:
            stats["payload_timestamps_without_f_port"] += 1
            continue
        packets.append(
            SourcePacket(
                target=target,
                timestamp_ms=timestamp_ms,
                frame_counter=integer_value(values["f_cnt"]),
                f_port=port_value(values["f_port"]),
                fields=fields,
            )
        )
    stats["source_packets"] = len(packets)
    stats["source_payload_points"] = sum(len(packet.fields) for packet in packets)
    return packets, dict(stats)


__all__ = [
    "ChirpStackTarget",
    "SourcePacket",
    "SourceValue",
    "build_packets",
    "integer_value",
    "port_value",
    "source_value_from_columns",
]
