"""Plan timestamp-safe fleet payload restoration from ThingsBoard records.

This module owns the pure data model, typed source projection, frame-counter correlation, and
line-protocol rendering shared by the fleet backfill and Dragino numeric rebuild commands.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math

from dashboard.influxdb.line_protocol import escape_measurement, render_tags


FRAME_MATCH_TOLERANCE_MS = 5 * 60 * 1000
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


@dataclass(frozen=True)
class PlannedPoint:
    """Describe one missing Influx payload field ready for a bounded write.

    Attributes:
        target: Canonical device/application identity.
        timestamp_ns: Selected Influx event timestamp in Unix nanoseconds.
        f_port: Canonical string representation of the uplink FPort.
        source_key: ThingsBoard ``data_*`` key restored by this point.
        source_value: Typed ThingsBoard value to render.
        whole_packet_missing: Whether no safe same-counter Influx packet was available.
    """

    target: ChirpStackTarget
    timestamp_ns: int
    f_port: str
    source_key: str
    source_value: SourceValue
    whole_packet_missing: bool

    @property
    def measurement(self) -> str:
        """Return the canonical ChirpStack Influx measurement name."""

        return f"device_frmpayload_{self.source_key}"


def parse_timestamp(value: str) -> int:
    """Parse a timezone-qualified RFC 3339 timestamp to Unix milliseconds.

    Args:
        value: RFC 3339 timestamp, with ``Z`` accepted for UTC.

    Returns:
        Unix timestamp in milliseconds.

    Raises:
        ValueError: If the timestamp is invalid or lacks timezone information.
    """

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return int(parsed.timestamp() * 1000)


def flux_timestamp(timestamp_ms: int) -> str:
    """Render Unix milliseconds as a Flux-compatible RFC 3339 timestamp.

    Args:
        timestamp_ms: Unix timestamp in milliseconds.

    Returns:
        UTC timestamp with millisecond precision and a trailing ``Z``.
    """

    return (
        datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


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

    number = float(value.value)
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f"expected integer telemetry, found {value.value!r}")
    return int(number)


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
        fields = {key: value for key, value in values.items() if key.startswith("data_")}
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


def nearest_frame_timestamp(
    packet: SourcePacket,
    frame_times: Mapping[tuple[str, int], Sequence[int]],
) -> int | None:
    """Return the nearest safe same-counter Influx timestamp.

    Args:
        packet: ThingsBoard packet requiring timestamp correlation.
        frame_times: Influx timestamps keyed by device name and frame counter.

    Returns:
        Nearest timestamp in nanoseconds within the safe tolerance, or ``None``.
    """

    candidates = frame_times.get((packet.target.device_name, packet.frame_counter), ())
    if not candidates:
        return None
    nearest = min(candidates, key=lambda value: abs(value // 1_000_000 - packet.timestamp_ms))
    if abs(nearest // 1_000_000 - packet.timestamp_ms) > FRAME_MATCH_TOLERANCE_MS:
        return None
    return nearest


def plan_missing_points(
    packets: Iterable[SourcePacket],
    *,
    frame_times: Mapping[tuple[str, int], Sequence[int]],
    payload_presence: set[tuple[str, str, int]],
) -> tuple[list[PlannedPoint], dict[str, int]]:
    """Plan absent payload fields using canonical timestamps when available.

    Args:
        packets: Typed ThingsBoard packets to compare with InfluxDB.
        frame_times: Influx timestamps keyed by device name and frame counter.
        payload_presence: Existing device, measurement, and timestamp identities.

    Returns:
        Missing point plans and correlation/planning counters.
    """

    planned: list[PlannedPoint] = []
    stats: dict[str, int] = defaultdict(int)
    for packet in packets:
        canonical_ns = nearest_frame_timestamp(packet, frame_times)
        whole_packet_missing = canonical_ns is None
        if whole_packet_missing:
            canonical_ns = packet.timestamp_ms * 1_000_000
            stats["missing_packets"] += 1
        else:
            stats["matched_packets"] += 1
        for source_key, current_source_value in packet.fields.items():
            measurement = f"device_frmpayload_{source_key}"
            identity = (packet.target.device_name, measurement, canonical_ns)
            if identity in payload_presence:
                stats["already_present_points"] += 1
                continue
            planned.append(
                PlannedPoint(
                    target=packet.target,
                    timestamp_ns=canonical_ns,
                    f_port=packet.f_port,
                    source_key=source_key,
                    source_value=current_source_value,
                    whole_packet_missing=whole_packet_missing,
                )
            )
            stats[
                "whole_packet_missing_points"
                if whole_packet_missing
                else "field_only_missing_points"
            ] += 1
    stats["planned_points"] = len(planned)
    return planned, dict(stats)


def _field_value(source_key: str, source: SourceValue) -> str:
    """Render a typed ThingsBoard value using the primary Influx field contract."""

    if source_key in NUMERIC_CANONICAL_KEYS:
        if source.kind not in {"float", "integer"}:
            raise ValueError(
                f"canonical numeric field {source_key} used ThingsBoard "
                f"{source.kind} storage: {source.value!r}"
            )
        number = float(source.value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite sensor value: {source.value!r}")
        return repr(number)
    if source.kind == "string":
        value = str(source.value).replace("\r", "").replace("\n", "")
        return json.dumps(value, ensure_ascii=False)
    if source.kind == "boolean":
        return "true" if bool(source.value) else "false"
    number = float(source.value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite sensor value: {source.value!r}")
    return repr(number)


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
    return (
        f"{escape_measurement(point.measurement)},{render_tags(tags)} "
        f"value={_field_value(point.source_key, point.source_value)} {point.timestamp_ns}"
    )
