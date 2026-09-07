"""Plan typed Dragino numeric history packets without live service dependencies."""

from __future__ import annotations

from typing import Any, cast

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Literal

from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    integer_value,
    port_value,
)
from dashboard.influxdb.fleet_backfill_planning import nearest_frame_timestamp
from dashboard.influxdb.line_protocol import escape_measurement, render_tags


HISTORY_START = "2025-10-23T00:00:00Z"
NUMERIC_KEYS = frozenset(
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
class NumericLine:
    """Pair one canonical measurement identity with its complete line protocol."""

    measurement: str
    line: str


@dataclass(frozen=True)
class NumericPacketPlan:
    """Describe typed numeric lines and the admitted timestamp source for one packet."""

    lines: tuple[NumericLine, ...]
    timestamp_source: Literal["canonical_influx", "thingsboard"]


def numeric_value(source: SourceValue) -> float:
    """Return a finite float only from ThingsBoard numeric storage columns.

    Args:
        source: Typed ThingsBoard value from one numeric sensor field.

    Returns:
        Finite floating-point representation used by the canonical Influx schema.

    Raises:
        ValueError: If the source uses string/boolean storage or is non-finite.
    """

    if source.kind not in {"float", "integer"}:
        raise ValueError(
            f"numeric schema source used ThingsBoard {source.kind} storage: {source.value!r}"
        )
    value = float(cast(Any, source.value))
    if not math.isfinite(value):
        raise ValueError(f"non-finite numeric schema source: {source.value!r}")
    return value


def numeric_line(
    target: ChirpStackTarget,
    *,
    source_key: str,
    source_value: SourceValue,
    f_port: str,
    timestamp_ns: int,
) -> str:
    """Build one float-valued canonical ChirpStack payload line.

    Args:
        target: Canonical application/device identity used for tags.
        source_key: ThingsBoard numeric payload key.
        source_value: Typed ThingsBoard numeric value.
        f_port: Canonical string representation of the packet FPort.
        timestamp_ns: Selected event timestamp in Unix nanoseconds.

    Returns:
        Complete InfluxDB line-protocol row.

    Raises:
        ValueError: If the source value violates the numeric schema.
    """

    measurement = escape_measurement(f"device_frmpayload_{source_key}")
    tags = {
        "application_name": target.application_name,
        "dev_eui": target.dev_eui,
        "device_name": target.device_name,
        "f_port": f_port,
    }
    return (
        f"{measurement},{render_tags(tags)} value={repr(numeric_value(source_value))} "
        f"{timestamp_ns}"
    )


def plan_numeric_packet(
    target: ChirpStackTarget,
    *,
    timestamp_ms: int,
    values: Mapping[str, SourceValue],
    frame_times: Mapping[tuple[str, int], Sequence[int]],
) -> NumericPacketPlan | None:
    """Plan every numeric line for one timestamp-grouped ThingsBoard packet.

    Args:
        target: Canonical ChirpStack application and device identity.
        timestamp_ms: Retained ThingsBoard packet timestamp in Unix milliseconds.
        values: Typed telemetry values grouped at the packet timestamp.
        frame_times: Existing Influx timestamps keyed by device and frame counter.

    Returns:
        Numeric line and timestamp-source plan, or ``None`` when the packet has no
        numeric fields.

    Raises:
        ValueError: If a numeric packet lacks frame counter/FPort or violates the
        numeric schema.
    """

    fields = {key: value for key, value in values.items() if key in NUMERIC_KEYS}
    if not fields:
        return None
    if "f_cnt" not in values or "f_port" not in values:
        raise ValueError(
            f"{target.device_name} numeric payload at {timestamp_ms} lacks f_cnt or f_port"
        )
    packet = SourcePacket(
        target=target,
        timestamp_ms=timestamp_ms,
        frame_counter=integer_value(values["f_cnt"]),
        f_port=port_value(values["f_port"]),
        fields=fields,
    )
    timestamp_ns = nearest_frame_timestamp(packet, frame_times)
    if timestamp_ns is None:
        timestamp_ns = timestamp_ms * 1_000_000
        timestamp_source: Literal["canonical_influx", "thingsboard"] = "thingsboard"
    else:
        timestamp_source = "canonical_influx"
    lines = tuple(
        NumericLine(
            measurement=f"device_frmpayload_{source_key}",
            line=numeric_line(
                target,
                source_key=source_key,
                source_value=source_value,
                f_port=packet.f_port,
                timestamp_ns=timestamp_ns,
            ),
        )
        for source_key, source_value in fields.items()
    )
    return NumericPacketPlan(lines=lines, timestamp_source=timestamp_source)


__all__ = [
    "HISTORY_START",
    "NUMERIC_KEYS",
    "NumericLine",
    "NumericPacketPlan",
    "numeric_line",
    "numeric_value",
    "plan_numeric_packet",
]
