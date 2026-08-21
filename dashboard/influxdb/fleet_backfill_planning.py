"""Plan timestamp-safe fleet payload restoration from ThingsBoard records.

Typed source projection belongs to :mod:`fleet_backfill_packets`, and line rendering belongs to
:mod:`fleet_backfill_serialization`. This module owns timestamp conversion, frame-counter
correlation, and missing-point selection.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget as _ChirpStackTarget,
    SourcePacket as _SourcePacket,
    SourceValue as _SourceValue,
)


FRAME_MATCH_TOLERANCE_MS = 5 * 60 * 1000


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

    target: _ChirpStackTarget
    timestamp_ns: int
    f_port: str
    source_key: str
    source_value: _SourceValue
    whole_packet_missing: bool

    @property
    def measurement(self) -> str:
        """Return the canonical ChirpStack Influx measurement name."""

        if self.source_key == "f_cnt":
            return "device_uplink"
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


def nearest_frame_timestamp(
    packet: _SourcePacket,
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
    packets: Iterable[_SourcePacket],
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
        if whole_packet_missing:
            metadata_identity = (packet.target.device_name, "device_uplink", canonical_ns)
            if metadata_identity in payload_presence:
                stats["already_present_points"] += 1
            else:
                planned.append(
                    PlannedPoint(
                        target=packet.target,
                        timestamp_ns=canonical_ns,
                        f_port=packet.f_port,
                        source_key="f_cnt",
                        source_value=_SourceValue(packet.frame_counter, "integer"),
                        whole_packet_missing=True,
                    )
                )
                stats["whole_packet_missing_points"] += 1
    stats["planned_points"] = len(planned)
    return planned, dict(stats)


__all__ = [
    "PlannedPoint",
    "flux_timestamp",
    "nearest_frame_timestamp",
    "parse_timestamp",
    "plan_missing_points",
]
