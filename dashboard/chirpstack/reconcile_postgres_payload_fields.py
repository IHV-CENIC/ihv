#!/usr/bin/env python3
"""Restore decoded fields retained in Postgres/Influx but absent from ThingsBoard."""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from typing import Any

import psycopg2

from dashboard.chirpstack.sensor_store_parity import (
    FrameIdentity,
    _read_thingsboard_frames,
    match_frame_identities,
)
from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from scripts.json_helpers import load_json_object, write_json
from scripts.time_helpers import utc_now_iso


_RAW_ALIAS_KEYS = frozenset({"data_data_sum", "data_datas_sum", "data_sum"})


def missing_thingsboard_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    postgres_objects: Mapping[int, Mapping[str, Any]],
    thingsboard_values: Mapping[tuple[int, str], Any],
    keys: Sequence[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Plan missing scalar values at the matched ThingsBoard frame timestamp."""

    records: dict[int, dict[str, Any]] = defaultdict(dict)
    conflicts: list[dict[str, Any]] = []
    for thingsboard_frame, postgres_frame in matches:
        object_payload = postgres_objects.get(postgres_frame.timestamp_ms, {})
        for key in keys:
            object_key = key.removeprefix("data_")
            if object_key not in object_payload:
                continue
            postgres_value = object_payload[object_key]
            if postgres_value is None or not isinstance(
                postgres_value, (bool, int, float, str)
            ):
                continue
            identity = (thingsboard_frame.timestamp_ms, key)
            if identity not in thingsboard_values:
                records[thingsboard_frame.timestamp_ms][key] = postgres_value
                continue
            thingsboard_value = thingsboard_values[identity]
            if not _same_scalar(postgres_value, thingsboard_value):
                conflicts.append(
                    {
                        "timestamp_ms": thingsboard_frame.timestamp_ms,
                        "frame_counter": thingsboard_frame.frame_counter,
                        "key": key,
                        "postgres_value": postgres_value,
                        "thingsboard_value": thingsboard_value,
                    }
                )
    return (
        [{"ts": timestamp, "values": records[timestamp]} for timestamp in sorted(records)],
        conflicts,
    )


def _same_scalar(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    return type(left) is type(right) and left == right


def _postgres_authoritative_keys(device_report: Mapping[str, Any]) -> list[str]:
    mismatches = device_report.get("decoded_payload_mismatches", [])
    if not isinstance(mismatches, list):
        raise ValueError("device payload mismatches must be a list")
    keys: list[str] = []
    for mismatch in mismatches:
        if not isinstance(mismatch, Mapping):
            raise ValueError("payload mismatch must be an object")
        key = str(mismatch.get("key", ""))
        if key in _RAW_ALIAS_KEYS:
            continue
        postgres = mismatch.get("influx_postgres")
        thingsboard = mismatch.get("thingsboard")
        if not isinstance(postgres, Mapping):
            continue
        postgres_count = int(postgres.get("value_count", 0))
        thingsboard_count = (
            int(thingsboard.get("value_count", 0)) if isinstance(thingsboard, Mapping) else 0
        )
        if postgres_count > thingsboard_count:
            keys.append(key)
    return sorted(set(keys))


def _timestamp_ms(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("parity timestamps must include a timezone")
    return int(parsed.timestamp() * 1_000)


def _required_environment(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def reconcile_postgres_payload_fields(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    thingsboard_config: Path,
    apply: bool,
) -> dict[str, Any]:
    """Plan or write Postgres-authoritative scalar fields missing in ThingsBoard."""

    start_ms = _timestamp_ms(str(parity_report["window_start"]))
    end_ms = _timestamp_ms(str(parity_report["window_end"]))
    thingsboard_devices = read_thingsboard_devices(thingsboard_connection)
    by_eui = {
        str(item["dev_eui"]).lower(): item
        for item in thingsboard_devices
        if item.get("dev_eui")
    }
    by_name = {str(item["name"]): item for item in thingsboard_devices}
    with thingsboard_connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    frame_counter_key = int(row[0])

    device_reports: list[dict[str, Any]] = []
    writes: dict[str, list[dict[str, Any]]] = {}
    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    for device_report in devices:
        if not isinstance(device_report, Mapping):
            raise ValueError("parity device entry must be an object")
        keys = _postgres_authoritative_keys(device_report)
        if not keys:
            continue
        device_name = str(device_report["device_name"])
        dev_eui = str(device_report["dev_eui"]).lower()
        source = by_eui.get(dev_eui) or by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")

        thingsboard_frames = _read_thingsboard_frames(
            thingsboard_connection,
            device_id=source["id"],
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        with postgres_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT observed_at_ns / 1000000, f_cnt, object
                FROM chirpstack.uplinks
                WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
                  AND f_cnt IS NOT NULL
                  AND sources @> ARRAY['influxdb']::text[]
                ORDER BY observed_at_ns
                """,
                (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000),
            )
            postgres_rows = list(cursor)
        postgres_frames = [
            FrameIdentity(int(timestamp_ms), int(frame_counter))
            for timestamp_ms, frame_counter, _object_payload in postgres_rows
        ]
        postgres_objects = {
            int(timestamp_ms): object_payload
            for timestamp_ms, _frame_counter, object_payload in postgres_rows
        }
        matches, missing_postgres, missing_thingsboard = match_frame_identities(
            thingsboard_frames,
            postgres_frames,
        )
        if missing_postgres or missing_thingsboard:
            raise ValueError(
                f"packet parity must be complete before field repair for {device_name}"
            )

        with thingsboard_connection.cursor() as cursor:
            cursor.execute(
                "SELECT key_id, key FROM key_dictionary WHERE key = ANY(%s)",
                (keys,),
            )
            key_rows = [(int(key_id), str(key)) for key_id, key in cursor]
        if {key for _key_id, key in key_rows} != set(keys):
            raise ValueError(f"ThingsBoard key dictionary is incomplete for {device_name}")
        with thingsboard_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                FROM ts_kv t
                JOIN key_dictionary kd ON kd.key_id = t.key
                WHERE t.entity_id = %s AND t.key = ANY(%s)
                  AND t.ts >= %s AND t.ts < %s
                """,
                (source["id"], [key_id for key_id, _key in key_rows], start_ms, end_ms),
            )
            value_rows = list(cursor)
        thingsboard_values: dict[tuple[int, str], Any] = {}
        for key, timestamp_ms, *columns in value_rows:
            value = source_value_from_columns(columns)
            if value is not None:
                thingsboard_values[(int(timestamp_ms), str(key))] = value.value

        records, conflicts = missing_thingsboard_values(
            matches,
            postgres_objects=postgres_objects,
            thingsboard_values=thingsboard_values,
            keys=keys,
        )
        if conflicts:
            raise ValueError(
                f"existing ThingsBoard payload conflicts for {device_name}: {conflicts[:3]}"
            )
        writes[str(source["id"])] = records
        device_reports.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "keys": keys,
                "planned_record_count": len(records),
                "planned_value_count": sum(len(record["values"]) for record in records),
            }
        )

    report: dict[str, Any] = {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": apply,
        "planned_device_count": len(device_reports),
        "planned_record_count": sum(item["planned_record_count"] for item in device_reports),
        "planned_value_count": sum(item["planned_value_count"] for item in device_reports),
        "written_record_count": 0,
        "written_value_count": 0,
        "write_retry_count": 0,
        "write_failure": None,
        "devices": device_reports,
        "credentials_in_report": False,
    }
    if not apply:
        return report
    session = load_authenticated_session(thingsboard_config)
    for device_id, records in writes.items():
        for batch in iter_telemetry_batches(records, batch_size=500):
            retries, failure = write_batch_with_retries(
                session,
                path=f"/api/plugins/telemetry/DEVICE/{device_id}/timeseries/ANY",
                batch=batch,
                max_attempts=3,
                retry_delay_seconds=1,
            )
            report["write_retry_count"] += retries
            if failure is not None:
                report["write_failure"] = failure
                return report
            report["written_record_count"] += len(batch)
            report["written_value_count"] += sum(len(record["values"]) for record in batch)
    return report


def main() -> int:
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
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    thingsboard_connection = None
    postgres_connection = None
    try:
        thingsboard_connection = psycopg2.connect(
            host=args.tb_host,
            port=args.tb_port,
            dbname="thingsboard",
            user="postgres",
            password=_required_environment(args.tb_password_env),
            connect_timeout=20,
        )
        postgres_connection = psycopg2.connect(
            host=args.postgres_host,
            port=args.postgres_port,
            dbname=args.postgres_db,
            user=args.postgres_user,
            password=_required_environment(args.postgres_password_env),
            connect_timeout=20,
        )
        report = reconcile_postgres_payload_fields(
            parity_report=load_json_object(args.parity_report),
            thingsboard_connection=thingsboard_connection,
            postgres_connection=postgres_connection,
            thingsboard_config=args.thingsboard_config,
            apply=args.apply,
        )
        write_json(args.output, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1 if report["write_failure"] else 0
    except (OSError, ValueError, psycopg2.Error) as error:
        print(f"Postgres payload-field reconciliation failed: {error}", file=sys.stderr)
        return 1
    finally:
        if postgres_connection is not None:
            postgres_connection.close()
        if thingsboard_connection is not None:
            thingsboard_connection.close()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["missing_thingsboard_values", "reconcile_postgres_payload_fields"]
