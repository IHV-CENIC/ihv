#!/usr/bin/env python3
"""Restore Influx/Postgres-only sensor uplinks into ThingsBoard telemetry."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
import os
from pathlib import Path
import sys
from typing import Any

import psycopg2

from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from scripts.json_helpers import load_json_object, write_json
from scripts.time_helpers import utc_now_iso


def thingsboard_values_from_uplink(
    *,
    frame_counter: int,
    f_port: int | None,
    dr: int | None,
    object_payload: Mapping[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Project one canonical uplink into scalar ThingsBoard telemetry values."""

    values: dict[str, Any] = {"f_cnt": frame_counter}
    if f_port is not None:
        values["f_port"] = f_port
    if dr is not None:
        values["dr"] = dr
    skipped: list[str] = []
    for key, value in object_payload.items():
        target_key = key if key.startswith("data_") else f"data_{key}"
        if value is None:
            continue
        if not isinstance(value, (bool, int, float, str)):
            skipped.append(target_key)
            continue
        existing = values.get(target_key)
        if existing is not None and existing != value:
            raise ValueError(f"conflicting ThingsBoard value for {target_key}")
        values[target_key] = value
    return values, sorted(skipped)


def plan_thingsboard_repairs(
    parity_report: Mapping[str, Any],
    postgres_connection: Any,
    thingsboard_connection: Any,
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Build per-device telemetry records for every Postgres-only frame."""

    sources = read_thingsboard_devices(thingsboard_connection)
    by_eui = {item["dev_eui"].lower(): item for item in sources if item.get("dev_eui")}
    by_name = {item["name"]: item for item in sources}
    records: dict[str, list[dict[str, Any]]] = {}
    skipped_nested: list[str] = []
    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    for item in devices:
        if not isinstance(item, Mapping):
            raise ValueError("parity report contains a non-object device")
        missing = item.get("influx_postgres_only_frames", [])
        if not isinstance(missing, list) or not missing:
            continue
        dev_eui = str(item.get("dev_eui", "")).lower()
        device_name = str(item.get("device_name", ""))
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
        start_ms = min(timestamp for timestamp, _counter in identities)
        end_ms = max(timestamp for timestamp, _counter in identities)
        counters = sorted({counter for _timestamp, counter in identities})
        with postgres_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT observed_at_ns / 1000000, f_cnt, f_port, dr, object
                FROM chirpstack.uplinks
                WHERE dev_eui = %s
                  AND observed_at_ns >= %s AND observed_at_ns < %s
                  AND f_cnt = ANY(%s)
                  AND sources @> ARRAY['influxdb']::text[]
                ORDER BY observed_at_ns
                """,
                (
                    dev_eui,
                    start_ms * 1_000_000,
                    (end_ms + 1) * 1_000_000,
                    counters,
                ),
            )
            rows = list(cursor)
        queried_by_identity = {
            (int(timestamp_ms), int(frame_counter)): (f_port, dr, object_payload)
            for timestamp_ms, frame_counter, f_port, dr, object_payload in rows
        }
        by_identity = {
            identity: queried_by_identity[identity]
            for identity in identities
            if identity in queried_by_identity
        }
        if set(by_identity) != identities:
            missing_identities = sorted(identities - set(by_identity))
            raise ValueError(
                f"Postgres parity identities changed for {device_name}: "
                f"missing={missing_identities[:3]}"
            )
        current_records: list[dict[str, Any]] = []
        for identity in sorted(identities):
            f_port, dr, object_payload = by_identity[identity]
            values, skipped = thingsboard_values_from_uplink(
                frame_counter=identity[1],
                f_port=f_port,
                dr=dr,
                object_payload=object_payload,
            )
            skipped_nested.extend(f"{device_name}:{identity[0]}:{key}" for key in skipped)
            current_records.append({"ts": identity[0], "values": values})
        records[source["id"]] = current_records
    return records, skipped_nested


def reconcile_sensor_store_parity(
    *,
    parity_report: Mapping[str, Any],
    postgres_connection: Any,
    thingsboard_connection: Any,
    thingsboard_config: Path,
    apply: bool,
) -> dict[str, Any]:
    """Plan or apply missing-only packet telemetry to ThingsBoard."""

    records, skipped_nested = plan_thingsboard_repairs(
        parity_report,
        postgres_connection,
        thingsboard_connection,
    )
    planned_records = sum(len(items) for items in records.values())
    planned_values = sum(
        len(record["values"]) for items in records.values() for record in items
    )
    report: dict[str, Any] = {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": apply,
        "planned_device_count": len(records),
        "planned_record_count": planned_records,
        "planned_value_count": planned_values,
        "written_record_count": 0,
        "written_value_count": 0,
        "skipped_nested_fields": skipped_nested,
        "write_retry_count": 0,
        "write_failure": None,
        "credentials_in_report": False,
    }
    if not apply or not records:
        return report

    session = load_authenticated_session(thingsboard_config)
    for device_id, device_records in records.items():
        for batch in iter_telemetry_batches(device_records, batch_size=500):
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


def _required_environment(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def main() -> int:
    """Run the reconciliation from a previously reviewed parity report."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--parity-report", type=Path, required=True)
    parser.add_argument("--postgres-host", default="127.0.0.1")
    parser.add_argument("--postgres-port", type=int, default=15433)
    parser.add_argument("--postgres-db", default="ihv-cenic")
    parser.add_argument("--postgres-user", default="ihv-cenic")
    parser.add_argument("--postgres-password-env", default="POSTGRES_PASSWORD")
    parser.add_argument("--tb-host", default="127.0.0.1")
    parser.add_argument("--tb-port", type=int, default=25432)
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    postgres_connection = None
    thingsboard_connection = None
    try:
        postgres_connection = psycopg2.connect(
            host=args.postgres_host,
            port=args.postgres_port,
            dbname=args.postgres_db,
            user=args.postgres_user,
            password=_required_environment(args.postgres_password_env),
            connect_timeout=20,
        )
        thingsboard_connection = psycopg2.connect(
            host=args.tb_host,
            port=args.tb_port,
            dbname="thingsboard",
            user="postgres",
            password=_required_environment(args.tb_password_env),
            connect_timeout=20,
        )
        report = reconcile_sensor_store_parity(
            parity_report=load_json_object(args.parity_report),
            postgres_connection=postgres_connection,
            thingsboard_connection=thingsboard_connection,
            thingsboard_config=args.thingsboard_config,
            apply=args.apply,
        )
        write_json(args.output, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1 if report["write_failure"] else 0
    except (OSError, ValueError, psycopg2.Error) as error:
        print(f"Sensor parity reconciliation failed: {error}", file=sys.stderr)
        return 1
    finally:
        if postgres_connection is not None:
            postgres_connection.close()
        if thingsboard_connection is not None:
            thingsboard_connection.close()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "plan_thingsboard_repairs",
    "reconcile_sensor_store_parity",
    "thingsboard_values_from_uplink",
]
