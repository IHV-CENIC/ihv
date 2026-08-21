#!/usr/bin/env python3
"""Restore ThingsBoard-only frame metadata and decoded payloads to Influx/Postgres."""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any

import psycopg2
from psycopg2.extras import register_uuid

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
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from dashboard.influxdb.sensor_notebook import DEFAULT_BUCKET, DEFAULT_ORG
from map.sensor_ingestion.contracts import (
    SensorUplink,
    historical_deduplication_id,
)
from map.sensor_ingestion.repository import SensorRepository
from scripts.json_helpers import load_json_object, write_json
from scripts.time_helpers import utc_now_iso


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


def reconcile_thingsboard_only_frames(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    repository: SensorRepository | None,
    influx_url: str,
    influx_token: str,
    org: str,
    bucket: str,
    batch_lines: int,
    apply: bool,
    device_names: set[str] | None = None,
) -> dict[str, Any]:
    """Plan or apply every ThingsBoard-only frame to Influx and Postgres."""

    sources = read_thingsboard_devices(thingsboard_connection)
    by_eui = {item["dev_eui"].lower(): item for item in sources if item.get("dev_eui")}
    by_name = {item["name"]: item for item in sources}
    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    with thingsboard_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT key_id, key FROM key_dictionary
            WHERE key LIKE 'data_%%' OR key IN ('f_cnt', 'f_port')
            """
        )
        telemetry_keys = [(int(key_id), str(key)) for key_id, key in cursor]
        telemetry_key_ids = [key_id for key_id, _key in telemetry_keys]

    device_reports: list[dict[str, Any]] = []
    selected_devices: set[str] = set()
    written_points = 0
    written_uplinks = 0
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
        application_name = str(item.get("application_name", ""))
        source = by_eui.get(dev_eui) or by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
        identities = {
            (int(frame["timestamp_ms"]), int(frame["frame_counter"]))
            for frame in missing
            if isinstance(frame, Mapping)
        }
        if len(identities) != len(missing):
            raise ValueError(f"invalid or duplicate parity identities for {device_name}")
        timestamps = sorted({timestamp for timestamp, _counter in identities})
        rows: list[tuple[str, int, object, object, object, object]] = []
        timestamps_by_day: dict[int, list[int]] = defaultdict(list)
        for timestamp in timestamps:
            timestamps_by_day[timestamp // 86_400_000].append(timestamp)
        for day_timestamps in timestamps_by_day.values():
            requested = set(day_timestamps)
            with thingsboard_connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                    FROM ts_kv t
                    JOIN key_dictionary kd ON kd.key_id = t.key
                    WHERE t.entity_id = %s AND t.key = ANY(%s)
                      AND t.ts >= %s AND t.ts <= %s
                    ORDER BY t.ts, kd.key
                    """,
                    (
                        source["id"],
                        telemetry_key_ids,
                        day_timestamps[0],
                        day_timestamps[-1],
                    ),
                )
                rows.extend(row for row in cursor if int(row[1]) in requested)
        target = ChirpStackTarget(application_name, device_name, dev_eui)
        queried_packets = recovery_packets_from_rows(target, rows)
        packets = [
            packet
            for packet in queried_packets
            if (packet.timestamp_ms, packet.frame_counter) in identities
        ]
        actual_identities = {(packet.timestamp_ms, packet.frame_counter) for packet in packets}
        if actual_identities != identities:
            raise ValueError(
                f"ThingsBoard parity identities changed for {device_name}: "
                f"missing={sorted(identities - actual_identities)[:3]}"
            )
        points, _stats = plan_missing_points(
            packets,
            frame_times={},
            payload_presence=set(),
        )
        device_report = {
            "device_name": device_name,
            "dev_eui": dev_eui,
            "planned_uplink_count": len(packets),
            "planned_point_count": len(points),
            "written_uplink_count": 0,
            "written_point_count": 0,
        }
        if apply:
            current_statuses = write_points(
                influx_url,
                influx_token,
                org,
                bucket,
                points,
                batch_lines,
                group_by_day=False,
            )
            statuses.extend(current_statuses)
            for offset in range(0, len(packets), 2_000):
                if repository is None:
                    raise AssertionError("applied reconciliation has no repository")
                batch = [
                    sensor_uplink_from_packet(packet)
                    for packet in packets[offset : offset + 2_000]
                ]
                repository.write_uplinks(batch)
            device_report["written_uplink_count"] = len(packets)
            device_report["written_point_count"] = len(points)
            written_uplinks += len(packets)
            written_points += len(points)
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
        "written_uplink_count": written_uplinks,
        "written_point_count": written_points,
        "write_batch_count": len(statuses),
        "write_http_statuses": sorted(set(statuses)),
        "devices": device_reports,
        "credentials_in_report": False,
    }


def _required_environment(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def main() -> int:
    """Run the ThingsBoard-only half of the reviewed parity repair."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--parity-report", type=Path, required=True)
    parser.add_argument("--tb-host", default="127.0.0.1")
    parser.add_argument("--tb-port", type=int, default=25432)
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument("--postgres-host", default="127.0.0.1")
    parser.add_argument("--postgres-port", type=int, default=15433)
    parser.add_argument("--postgres-db", default="ihv-cenic")
    parser.add_argument("--postgres-user", default="ihv-cenic")
    parser.add_argument("--postgres-password-env", default="POSTGRES_PASSWORD")
    parser.add_argument("--influx-url", default="http://127.0.0.1:18086")
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--batch-lines", type=int, default=2_500)
    parser.add_argument(
        "--device",
        action="append",
        default=[],
        help="Repair only this exact device name; repeat for multiple devices",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    thingsboard_connection = None
    repository = None
    try:
        thingsboard_connection = psycopg2.connect(
            host=args.tb_host,
            port=args.tb_port,
            dbname="thingsboard",
            user="postgres",
            password=_required_environment(args.tb_password_env),
            connect_timeout=20,
        )
        token = _required_environment(args.influx_token_env) if args.apply else "dry-run"
        if args.apply:
            postgres_connection = psycopg2.connect(
                host=args.postgres_host,
                port=args.postgres_port,
                dbname=args.postgres_db,
                user=args.postgres_user,
                password=_required_environment(args.postgres_password_env),
                connect_timeout=20,
            )
            register_uuid(conn_or_curs=postgres_connection)
            repository = SensorRepository(postgres_connection)
        report = reconcile_thingsboard_only_frames(
            parity_report=load_json_object(args.parity_report),
            thingsboard_connection=thingsboard_connection,
            repository=repository,
            influx_url=args.influx_url,
            influx_token=token,
            org=args.org,
            bucket=args.bucket,
            batch_lines=args.batch_lines,
            apply=args.apply,
            device_names=set(args.device) or None,
        )
        write_json(args.output, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, psycopg2.Error) as error:
        print(f"ThingsBoard-only frame reconciliation failed: {error}", file=sys.stderr)
        return 1
    finally:
        if repository is not None:
            repository.close()
        if thingsboard_connection is not None:
            thingsboard_connection.close()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "reconcile_thingsboard_only_frames",
    "recovery_packets_from_rows",
    "sensor_uplink_from_packet",
]
