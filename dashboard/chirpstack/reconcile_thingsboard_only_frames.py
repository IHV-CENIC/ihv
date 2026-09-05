#!/usr/bin/env python3
"""Restore ThingsBoard-only frame metadata and decoded payloads to Influx/Postgres."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from dashboard.influxdb.fleet_backfill_influx import write_points
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    integer_value,
    port_value,
    source_value_from_columns,
)
from dashboard.influxdb.fleet_backfill_planning import plan_missing_points
from dashboard.influxdb.fleet_backfill_sources import (
    read_thingsboard_devices,
    telemetry_key_ids,
)
from map.sensor_ingestion.contracts import (
    SensorUplink,
    historical_deduplication_id,
)
from map.sensor_ingestion.repository import SensorRepository
from scripts.time_helpers import utc_now_iso


_UPLINK_WRITE_BATCH = 2_000


def recovery_packets_from_rows(
    target: ChirpStackTarget,
    rows: Sequence[tuple[str, int, object, object, object, object]],
) -> list[SourcePacket]:
    """Project exact-timestamp ThingsBoard rows, including metadata-only frames."""

    grouped: dict[int, dict[str, SourceValue]] = defaultdict(dict)
    for key, timestamp_ms, *columns in rows:
        value = source_value_from_columns(columns)
        if value is None:
            raise ValueError(f"malformed ThingsBoard value for {key} at {timestamp_ms}")
        if key in grouped[timestamp_ms]:
            raise ValueError(f"duplicate ThingsBoard key {key} at {timestamp_ms}")
        grouped[timestamp_ms][key] = value
    packets: list[SourcePacket] = []
    for timestamp_ms, values in sorted(grouped.items()):
        if "f_cnt" not in values or "f_port" not in values:
            raise ValueError(f"ThingsBoard packet metadata is incomplete at {timestamp_ms}")
        packets.append(
            SourcePacket(
                target=target,
                timestamp_ms=timestamp_ms,
                frame_counter=integer_value(values["f_cnt"]),
                f_port=port_value(values["f_port"]),
                fields={
                    key: value for key, value in values.items() if key.startswith("data_")
                },
            )
        )
    return packets


def sensor_uplink_from_packet(packet: SourcePacket) -> SensorUplink:
    """Build the canonical Postgres row represented by one retained ThingsBoard packet."""

    observed_at_ns = packet.timestamp_ms * 1_000_000
    return SensorUplink(
        deduplication_id=historical_deduplication_id(
            packet.target.dev_eui.lower(), observed_at_ns
        ),
        observed_at=datetime.fromtimestamp(packet.timestamp_ms / 1_000, timezone.utc),
        observed_at_ns=observed_at_ns,
        tenant_id=None,
        tenant_name=None,
        application_id=None,
        application_name=packet.target.application_name,
        device_profile_id=None,
        device_profile_name=None,
        device_name=packet.target.device_name,
        dev_eui=packet.target.dev_eui.lower(),
        tags={},
        dev_addr=None,
        adr=None,
        dr=None,
        f_cnt=packet.frame_counter,
        f_port=int(packet.f_port),
        confirmed=None,
        data=None,
        object={
            key.removeprefix("data_"): value.value for key, value in packet.fields.items()
        },
        rx_info=(),
        tx_info={},
        raw_event=None,
        sources=("influxdb", "thingsboard_reconciled"),
    )


@dataclass(frozen=True)
class InfluxWriteTarget:
    """Destination and batching policy for one reconciliation's Influx writes.

    Attributes:
        url: InfluxDB base URL.
        token: Write token, or a placeholder during a dry run that never writes.
        org: InfluxDB organization.
        bucket: Destination bucket.
        batch_lines: Maximum line-protocol lines per write request.
    """

    url: str
    token: str
    org: str
    bucket: str
    batch_lines: int


def reconcile_thingsboard_only_frames(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    repository: SensorRepository | None,
    influx: InfluxWriteTarget,
    apply: bool,
    device_names: set[str] | None = None,
) -> dict[str, Any]:
    """Plan or apply every ThingsBoard-only frame to Influx and Postgres.

    Args:
        parity_report: Sensor-store parity report naming each device's missing frames.
        thingsboard_connection: Open ThingsBoard database connection.
        repository: Open sensor repository, required when ``apply`` is set.
        influx: Destination and batching policy for planned points.
        apply: Whether to write the planned points and uplinks.
        device_names: Optional exact device selection every named device must satisfy.

    Returns:
        A credential-free schema-v1 plan or apply report.

    Raises:
        ValueError: If the parity report is malformed, a ThingsBoard source is missing, the
            recovered frames no longer match the report, or a selected device has no
            ThingsBoard-only frames.

    Side Effects:
        Writes Influx points and Postgres uplinks when ``apply`` is set.
    """

    sources = read_thingsboard_devices(thingsboard_connection)
    by_eui = {item["dev_eui"].lower(): item for item in sources if item.get("dev_eui")}
    by_name = {item["name"]: item for item in sources}
    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    key_ids = telemetry_key_ids(thingsboard_connection)

    device_reports: list[dict[str, Any]] = []
    selected_devices: set[str] = set()
    statuses: list[int] = []
    for item in devices:
        if not isinstance(item, Mapping):
            raise ValueError("parity report contains a non-object device")
        missing = item.get("thingsboard_only_frames", [])
        if not isinstance(missing, list) or not missing:
            continue
        device_name = str(item.get("device_name", ""))
        if device_names is not None and device_name not in device_names:
            continue
        selected_devices.add(device_name)
        dev_eui = str(item.get("dev_eui", "")).lower()
        source = by_eui.get(dev_eui) or by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
        identities = reported_frame_identities(missing, device_name=device_name)
        rows = _device_frame_rows(
            thingsboard_connection,
            entity_id=source["id"],
            key_ids=key_ids,
            timestamps=sorted({timestamp for timestamp, _counter in identities}),
        )
        packets = recovered_packets(
            rows,
            target=ChirpStackTarget(
                str(item.get("application_name", "")),
                device_name,
                dev_eui,
            ),
            identities=identities,
        )
        points, _stats = plan_missing_points(packets, frame_times={}, payload_presence=set())
        device_report = {
            "device_name": device_name,
            "dev_eui": dev_eui,
            "planned_uplink_count": len(packets),
            "planned_point_count": len(points),
            "written_uplink_count": 0,
            "written_point_count": 0,
        }
        if apply:
            statuses.extend(
                _write_device(packets, points, influx=influx, repository=repository)
            )
            device_report["written_uplink_count"] = len(packets)
            device_report["written_point_count"] = len(points)
        device_reports.append(device_report)
    if device_names is not None and selected_devices != device_names:
        missing_devices = sorted(device_names - selected_devices)
        raise ValueError(
            f"parity report has no ThingsBoard-only frames for: {missing_devices}"
        )
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": apply,
        "planned_device_count": len(device_reports),
        "planned_uplink_count": sum(item["planned_uplink_count"] for item in device_reports),
        "planned_point_count": sum(item["planned_point_count"] for item in device_reports),
        "written_uplink_count": sum(item["written_uplink_count"] for item in device_reports),
        "written_point_count": sum(item["written_point_count"] for item in device_reports),
        "write_batch_count": len(statuses),
        "write_http_statuses": sorted(set(statuses)),
        "devices": device_reports,
        "credentials_in_report": False,
    }


def reported_frame_identities(
    missing: Sequence[Any],
    *,
    device_name: str,
) -> set[tuple[int, int]]:
    """Return the exact frame identities one parity report claims are ThingsBoard-only.

    Args:
        missing: Reported frame entries carrying a timestamp and frame counter.
        device_name: Device named in validation errors.

    Returns:
        Timestamp and frame-counter pairs, one per reported entry.

    Raises:
        ValueError: If an entry is malformed or two entries share an identity, either of which
            would let a recovered frame stand in for one the report did not name.
    """

    identities = {
        (int(frame["timestamp_ms"]), int(frame["frame_counter"]))
        for frame in missing
        if isinstance(frame, Mapping)
    }
    if len(identities) != len(missing):
        raise ValueError(f"invalid or duplicate parity identities for {device_name}")
    return identities


def recovered_packets(
    rows: Sequence[tuple[str, int, object, object, object, object]],
    *,
    target: ChirpStackTarget,
    identities: set[tuple[int, int]],
) -> list[SourcePacket]:
    """Return the packets the parity report named, proving none drifted since it was written.

    Args:
        rows: Raw ThingsBoard telemetry rows covering at least the reported timestamps.
        target: ChirpStack identity applied to every recovered packet.
        identities: Frame identities the parity report named.

    Returns:
        One packet per reported identity, in query order.

    Raises:
        ValueError: If the recovered identities differ from the reported ones, which means the
            source moved and the plan would no longer describe the same frames.
    """

    packets = [
        packet
        for packet in recovery_packets_from_rows(target, rows)
        if (packet.timestamp_ms, packet.frame_counter) in identities
    ]
    recovered = {(packet.timestamp_ms, packet.frame_counter) for packet in packets}
    if recovered != identities:
        raise ValueError(
            f"ThingsBoard parity identities changed for {target.device_name}: "
            f"missing={sorted(identities - recovered)[:3]}"
        )
    return packets


def _device_frame_rows(
    connection: Any,
    *,
    entity_id: Any,
    key_ids: Sequence[int],
    timestamps: Sequence[int],
) -> list[tuple[str, int, object, object, object, object]]:
    """Read telemetry rows for exactly the requested timestamps, one bounded day at a time.

    Timestamps are grouped by UTC day so each query scans a bounded range instead of the whole
    reported span, and rows outside the requested set are discarded.

    Args:
        connection: Open ThingsBoard database connection.
        entity_id: ThingsBoard device entity to read.
        key_ids: Telemetry key IDs to include.
        timestamps: Exact millisecond timestamps to recover, in ascending order.

    Returns:
        Key, timestamp, and typed value columns for the requested timestamps.
    """

    timestamps_by_day: dict[int, list[int]] = defaultdict(list)
    for timestamp in timestamps:
        timestamps_by_day[timestamp // 86_400_000].append(timestamp)
    rows: list[tuple[str, int, object, object, object, object]] = []
    for day_timestamps in timestamps_by_day.values():
        requested = set(day_timestamps)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                FROM ts_kv t
                JOIN key_dictionary kd ON kd.key_id = t.key
                WHERE t.entity_id = %s AND t.key = ANY(%s)
                  AND t.ts >= %s AND t.ts <= %s
                ORDER BY t.ts, kd.key
                """,
                (entity_id, list(key_ids), day_timestamps[0], day_timestamps[-1]),
            )
            rows.extend(row for row in cursor if int(row[1]) in requested)
    return rows


def _write_device(
    packets: Sequence[SourcePacket],
    points: Sequence[Any],
    *,
    influx: InfluxWriteTarget,
    repository: SensorRepository | None,
) -> list[int]:
    """Write one device's planned points and uplinks, returning the Influx write statuses.

    Args:
        packets: Recovered packets to persist as canonical Postgres uplinks.
        points: Planned Influx line-protocol points.
        influx: Destination and batching policy.
        repository: Open sensor repository; an applied run cannot proceed without one.

    Returns:
        HTTP statuses from every Influx write request.

    Side Effects:
        Writes to both Influx and Postgres.
    """

    if repository is None:
        raise AssertionError("applied reconciliation has no repository")
    statuses = write_points(
        influx.url,
        influx.token,
        influx.org,
        influx.bucket,
        points,
        influx.batch_lines,
        group_by_day=False,
    )
    for offset in range(0, len(packets), _UPLINK_WRITE_BATCH):
        repository.write_uplinks(
            [
                sensor_uplink_from_packet(packet)
                for packet in packets[offset : offset + _UPLINK_WRITE_BATCH]
            ]
        )
    return statuses


__all__ = [
    "InfluxWriteTarget",
    "reconcile_thingsboard_only_frames",
    "recovered_packets",
    "recovery_packets_from_rows",
    "reported_frame_identities",
    "sensor_uplink_from_packet",
]
