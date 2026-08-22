#!/usr/bin/env python3
"""Restore decoded fields retained in Postgres/Influx but absent from ThingsBoard."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from dashboard.chirpstack.sensor_store_parity import (
    FrameIdentity,
    match_frame_identities,
)
from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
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


def _read_missing_thingsboard_frames(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    value_key: int | None,
    start_ms: int,
    end_ms: int,
) -> list[FrameIdentity]:
    """Read counter-bearing frames that do not already retain one payload key."""

    with connection.cursor() as cursor:
        if value_key is None:
            cursor.execute(
                """
                SELECT ts, dbl_v, long_v, str_v, bool_v
                FROM ts_kv
                WHERE entity_id = %s AND key = %s AND ts >= %s AND ts < %s
                ORDER BY ts
                """,
                (device_id, frame_counter_key, start_ms, end_ms),
            )
        else:
            cursor.execute(
                """
                SELECT frame.ts, frame.dbl_v, frame.long_v, frame.str_v, frame.bool_v
                FROM ts_kv frame
                WHERE frame.entity_id = %s AND frame.key = %s
                  AND frame.ts >= %s AND frame.ts < %s
                  AND NOT EXISTS (
                    SELECT 1
                    FROM ts_kv value
                    WHERE value.entity_id = frame.entity_id
                      AND value.key = %s
                      AND value.ts >= %s AND value.ts < %s
                      AND value.ts = frame.ts
                  )
                ORDER BY frame.ts
                """,
                (
                    device_id,
                    frame_counter_key,
                    start_ms,
                    end_ms,
                    value_key,
                    start_ms,
                    end_ms,
                ),
            )
        rows = list(cursor)
    frames: list[FrameIdentity] = []
    for timestamp_ms, *columns in rows:
        value = source_value_from_columns(columns)
        if value is None:
            continue
        number = float(value.value)
        if not number.is_integer():
            raise ValueError(f"non-integer ThingsBoard f_cnt at {timestamp_ms}")
        frames.append(FrameIdentity(int(timestamp_ms), int(number)))
    return frames


def _read_scalar_postgres_rows(
    connection: Any,
    *,
    dev_eui: str,
    object_key: str,
    start_ms: int,
    end_ms: int,
) -> list[tuple[int, int, Mapping[str, Any]]]:
    """Read only frames whose decoded object retains a repairable scalar key."""

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT observed_at_ns / 1000000, f_cnt, object -> %s
            FROM chirpstack.uplinks
            WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
              AND f_cnt IS NOT NULL
              AND sources @> ARRAY['influxdb']::text[]
              AND jsonb_typeof(object -> %s) IN ('boolean', 'number', 'string')
            ORDER BY observed_at_ns
            """,
            (
                object_key,
                dev_eui,
                start_ms * 1_000_000,
                end_ms * 1_000_000,
                object_key,
            ),
        )
        return [
            (int(timestamp_ms), int(frame_counter), {object_key: scalar_value})
            for timestamp_ms, frame_counter, scalar_value in cursor
        ]


def reconcile_postgres_payload_fields(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    thingsboard_config: Path,
    apply: bool,
) -> dict[str, Any]:
    """Plan or write Postgres-authoritative scalar fields missing in ThingsBoard."""

    if not parity_report.get("all_counter_bearing_frames_match"):
        raise ValueError("packet parity must be complete before field repair")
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

        with thingsboard_connection.cursor() as cursor:
            cursor.execute(
                "SELECT key_id, key FROM key_dictionary WHERE key = ANY(%s)",
                (keys,),
            )
            key_rows = [(int(key_id), str(key)) for key_id, key in cursor]
        key_ids = {key: key_id for key_id, key in key_rows}
        records_by_timestamp: dict[int, dict[str, Any]] = defaultdict(dict)
        repairable_keys: list[str] = []
        skipped_non_scalar_keys: list[str] = []
        for key in keys:
            object_key = key.removeprefix("data_")
            postgres_rows = _read_scalar_postgres_rows(
                postgres_connection,
                dev_eui=dev_eui,
                object_key=object_key,
                start_ms=start_ms,
                end_ms=end_ms,
            )
            if not postgres_rows:
                skipped_non_scalar_keys.append(key)
                continue
            repairable_keys.append(key)
            thingsboard_frames = _read_missing_thingsboard_frames(
                thingsboard_connection,
                device_id=source["id"],
                frame_counter_key=frame_counter_key,
                value_key=key_ids.get(key),
                start_ms=start_ms,
                end_ms=end_ms,
            )
            postgres_frames = [
                FrameIdentity(timestamp_ms, frame_counter)
                for timestamp_ms, frame_counter, _object_payload in postgres_rows
            ]
            postgres_objects = {
                timestamp_ms: object_payload
                for timestamp_ms, _frame_counter, object_payload in postgres_rows
            }
            matches, _missing_postgres, _missing_thingsboard = match_frame_identities(
                thingsboard_frames,
                postgres_frames,
            )
            key_records, conflicts = missing_thingsboard_values(
                matches,
                postgres_objects=postgres_objects,
                thingsboard_values={},
                keys=[key],
            )
            if conflicts:
                raise ValueError(
                    f"existing ThingsBoard payload conflicts for {device_name}: "
                    f"{conflicts[:3]}"
                )
            for record in key_records:
                records_by_timestamp[int(record["ts"])].update(record["values"])
        records = [
            {"ts": timestamp_ms, "values": records_by_timestamp[timestamp_ms]}
            for timestamp_ms in sorted(records_by_timestamp)
        ]
        writes[str(source["id"])] = records
        device_reports.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "keys": repairable_keys,
                "skipped_non_scalar_keys": skipped_non_scalar_keys,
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


__all__ = ["missing_thingsboard_values", "reconcile_postgres_payload_fields"]
