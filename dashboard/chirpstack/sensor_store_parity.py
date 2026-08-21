"""Audit retained LoRaWAN frame identities across ThingsBoard and Postgres.

Postgres historical frame metadata is sourced from InfluxDB, so this comparison detects
packet-level delivery differences between the two original ChirpStack integrations without
mistaking separately recorded sink timestamps for different radio frames.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any, Sequence

import psycopg2

from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from scripts.json_helpers import write_json
from scripts.time_helpers import utc_now_iso


MATCH_TOLERANCE_MS = 5 * 60 * 1_000


@dataclass(frozen=True, order=True)
class FrameIdentity:
    """Identify one retained frame by sink timestamp and LoRaWAN frame counter."""

    timestamp_ms: int
    frame_counter: int


def match_frame_identities(
    thingsboard: Sequence[FrameIdentity],
    postgres: Sequence[FrameIdentity],
    *,
    tolerance_ms: int = MATCH_TOLERANCE_MS,
) -> tuple[
    list[tuple[FrameIdentity, FrameIdentity]],
    list[FrameIdentity],
    list[FrameIdentity],
]:
    """Match same-counter frames within a bounded timestamp tolerance.

    Frame counters may repeat after a device reset, so matches use the nearest unused
    same-counter candidate rather than treating the counter as globally unique.
    """

    if tolerance_ms < 0:
        raise ValueError("frame match tolerance must be non-negative")
    by_counter: dict[int, list[tuple[int, int, FrameIdentity]]] = defaultdict(list)
    for index, frame in enumerate(postgres):
        by_counter[frame.frame_counter].append((frame.timestamp_ms, index, frame))
    for candidates in by_counter.values():
        candidates.sort()

    used: set[int] = set()
    matched: list[tuple[FrameIdentity, FrameIdentity]] = []
    missing_postgres: list[FrameIdentity] = []
    for source in sorted(thingsboard):
        candidates = by_counter.get(source.frame_counter, [])
        insertion = bisect_left(candidates, (source.timestamp_ms, -1, source))
        nearest: tuple[int, int, FrameIdentity] | None = None
        for offset in range(len(candidates)):
            indexes = (insertion - 1 - offset, insertion + offset)
            found_within_boundary = False
            for candidate_index in indexes:
                if candidate_index < 0 or candidate_index >= len(candidates):
                    continue
                timestamp_ms, global_index, candidate = candidates[candidate_index]
                distance = abs(timestamp_ms - source.timestamp_ms)
                if distance <= tolerance_ms:
                    found_within_boundary = True
                    if global_index not in used and (
                        nearest is None or distance < abs(nearest[0] - source.timestamp_ms)
                    ):
                        nearest = (timestamp_ms, global_index, candidate)
            if nearest is not None or not found_within_boundary:
                break
        if nearest is None:
            missing_postgres.append(source)
            continue
        used.add(nearest[1])
        matched.append((source, nearest[2]))

    missing_thingsboard = [frame for index, frame in enumerate(postgres) if index not in used]
    return matched, missing_postgres, missing_thingsboard


def audit_sensor_store_parity(
    thingsboard_connection: Any,
    postgres_connection: Any,
    *,
    start_ms: int,
    end_ms: int,
    device_names: set[str] | None = None,
) -> dict[str, Any]:
    """Compare every counter-bearing Influx/Postgres frame with ThingsBoard."""

    if end_ms <= start_ms:
        raise ValueError("end must be after start")
    for connection in (thingsboard_connection, postgres_connection):
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
    thingsboard_devices = read_thingsboard_devices(thingsboard_connection)
    by_eui = {
        item["dev_eui"].lower(): item for item in thingsboard_devices if item.get("dev_eui")
    }
    by_name = {item["name"]: item for item in thingsboard_devices}
    with thingsboard_connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    frame_counter_key = int(row[0])

    with postgres_connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT dev_eui, min(device_name), min(application_name)
            FROM chirpstack.uplinks
            WHERE observed_at_ns >= %s AND observed_at_ns < %s
              AND sources @> ARRAY['influxdb']::text[]
            GROUP BY dev_eui
            ORDER BY min(device_name), dev_eui
            """,
            (start_ms * 1_000_000, end_ms * 1_000_000),
        )
        inventory = list(cursor)

    devices: list[dict[str, Any]] = []
    for dev_eui, device_name, application_name in inventory:
        if device_names is not None and device_name not in device_names:
            continue
        source = by_eui.get(dev_eui.lower()) or by_name.get(device_name)
        if source is None:
            devices.append(
                {
                    "device_name": device_name,
                    "dev_eui": dev_eui,
                    "application_name": application_name,
                    "thingsboard_source_found": False,
                }
            )
            continue
        thingsboard_frames = _read_thingsboard_frames(
            thingsboard_connection,
            device_id=source["id"],
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_frames = _read_postgres_frames(
            postgres_connection,
            dev_eui=dev_eui,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        matched, missing_postgres, missing_thingsboard = match_frame_identities(
            thingsboard_frames,
            postgres_frames,
        )
        thingsboard_payload = _read_thingsboard_payload_digests(
            thingsboard_connection,
            device_id=source["id"],
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_payload = _read_postgres_payload_digests(
            postgres_connection,
            dev_eui=dev_eui,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        payload_keys = sorted(set(thingsboard_payload) | set(postgres_payload))
        payload_mismatches = [
            {
                "key": key,
                "thingsboard": thingsboard_payload.get(key),
                "influx_postgres": postgres_payload.get(key),
            }
            for key in payload_keys
            if thingsboard_payload.get(key) != postgres_payload.get(key)
        ]
        deltas = [right.timestamp_ms - left.timestamp_ms for left, right in matched]
        devices.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "application_name": application_name,
                "thingsboard_source_found": True,
                "thingsboard_frame_count": len(thingsboard_frames),
                "influx_postgres_frame_count": len(postgres_frames),
                "matched_frame_count": len(matched),
                "thingsboard_only_frame_count": len(missing_postgres),
                "influx_postgres_only_frame_count": len(missing_thingsboard),
                "maximum_matched_timestamp_delta_ms": max(
                    (abs(value) for value in deltas), default=None
                ),
                "decoded_payload_key_count": len(payload_keys),
                "decoded_payload_mismatch_count": len(payload_mismatches),
                "decoded_payload_digests_match": not payload_mismatches,
                "decoded_payload_mismatches": payload_mismatches,
                "thingsboard_only_frames": [_frame_record(item) for item in missing_postgres],
                "influx_postgres_only_frames": [
                    _frame_record(item) for item in missing_thingsboard
                ],
            }
        )
    if device_names is not None:
        selected_devices = {str(item["device_name"]) for item in devices}
        if selected_devices != device_names:
            missing_devices = sorted(device_names - selected_devices)
            raise ValueError(f"Postgres inventory has no selected devices: {missing_devices}")
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "window_start": _format_timestamp(start_ms),
        "window_end": _format_timestamp(end_ms),
        "match_tolerance_ms": MATCH_TOLERANCE_MS,
        "scope": (
            "ThingsBoard f_cnt telemetry versus Influx-derived counter-bearing Postgres rows"
        ),
        "device_count": len(devices),
        "matched_frame_count": sum(item.get("matched_frame_count", 0) for item in devices),
        "thingsboard_only_frame_count": sum(
            item.get("thingsboard_only_frame_count", 0) for item in devices
        ),
        "influx_postgres_only_frame_count": sum(
            item.get("influx_postgres_only_frame_count", 0) for item in devices
        ),
        "decoded_payload_mismatch_count": sum(
            item.get("decoded_payload_mismatch_count", 0) for item in devices
        ),
        "all_counter_bearing_frames_match": all(
            item.get("thingsboard_source_found")
            and item.get("thingsboard_only_frame_count") == 0
            and item.get("influx_postgres_only_frame_count") == 0
            for item in devices
        ),
        "all_decoded_payload_digests_match": all(
            item.get("thingsboard_source_found")
            and item.get("decoded_payload_mismatch_count") == 0
            for item in devices
        ),
        "devices": devices,
        "credentials_in_report": False,
    }


def _read_thingsboard_frames(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
) -> list[FrameIdentity]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT ts, dbl_v, long_v, str_v, bool_v
            FROM ts_kv
            WHERE entity_id = %s AND key = %s AND ts >= %s AND ts < %s
            ORDER BY ts
            """,
            (device_id, frame_counter_key, start_ms, end_ms),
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


def _read_postgres_frames(
    connection: Any,
    *,
    dev_eui: str,
    start_ms: int,
    end_ms: int,
) -> list[FrameIdentity]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT observed_at_ns / 1000000, f_cnt
            FROM chirpstack.uplinks
            WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
              AND f_cnt IS NOT NULL
              AND sources @> ARRAY['influxdb']::text[]
            ORDER BY observed_at_ns
            """,
            (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000),
        )
        return [
            FrameIdentity(int(timestamp_ms), int(counter)) for timestamp_ms, counter in cursor
        ]


def _read_thingsboard_payload_digests(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
) -> dict[str, dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key LIKE 'data_%%'")
        payload_key_ids = [int(row[0]) for row in cursor]
        if not payload_key_ids:
            return {}
        cursor.execute(
            """
            WITH counters AS (
                SELECT ts, COALESCE(long_v, dbl_v::bigint) AS frame_counter
                FROM ts_kv
                WHERE entity_id = %s AND key = %s AND ts >= %s AND ts < %s
            ), payload AS (
                SELECT CASE
                         WHEN kd.key = 'data_sum' THEN 'data_data_sum'
                         ELSE kd.key
                       END AS key_name,
                       t.ts,
                       CASE
                         WHEN kd.key LIKE 'data_messages_0_%%Version'
                           AND t.dbl_v IS NOT NULL THEN
                           's:' || length(trim_scale(t.dbl_v::numeric)::text)::text || ':'
                             || trim_scale(t.dbl_v::numeric)::text
                         WHEN kd.key LIKE 'data_messages_0_%%Version'
                           AND t.long_v IS NOT NULL THEN
                           's:' || length(t.long_v::text)::text || ':' || t.long_v::text
                         WHEN t.dbl_v IS NOT NULL
                           THEN 'n:' || trim_scale(t.dbl_v::numeric)::text
                         WHEN t.long_v IS NOT NULL
                           THEN 'n:' || trim_scale(t.long_v::numeric)::text
                         WHEN t.str_v IS NOT NULL AND kd.key IN (
                           'data_sum', 'data_data_sum', 'data_datas_sum'
                         ) THEN
                           's:' || length(regexp_replace(
                             t.str_v, '[[:space:]]', '', 'g'
                           ))::text || ':' || regexp_replace(
                             t.str_v, '[[:space:]]', '', 'g'
                           )
                         WHEN t.str_v IS NOT NULL AND kd.key = 'data_payload' THEN
                           's:' || length(upper(trim(t.str_v)))::text || ':'
                             || upper(trim(t.str_v))
                         WHEN t.str_v IS NOT NULL
                           THEN 's:' || length(t.str_v)::text || ':' || t.str_v
                         WHEN t.bool_v IS NOT NULL
                           THEN 'b:' || t.bool_v::text
                         WHEN t.json_v IS NOT NULL
                           THEN 'j:' || t.json_v::jsonb::text
                       END AS canonical_value
                FROM ts_kv t
                JOIN key_dictionary kd ON kd.key_id = t.key
                WHERE t.entity_id = %s AND t.ts >= %s AND t.ts < %s
                  AND t.key = ANY(%s)
            ), frame_values AS (
                SELECT p.key_name,
                       c.frame_counter::text || chr(31) || p.canonical_value AS value
                FROM payload p
                JOIN counters c USING (ts)
                WHERE p.canonical_value IS NOT NULL
            )
            SELECT key_name, count(*),
                   md5(
                       count(*)::text || ':' ||
                       sum((
                         ('x' || substr(md5(value), 1, 16))::bit(64)::bigint
                       )::numeric)::text
                       || ':' ||
                       sum((
                         ('x' || substr(md5(value), 17, 16))::bit(64)::bigint
                       )::numeric)::text
                   )
            FROM frame_values
            GROUP BY key_name
            ORDER BY key_name
            """,
            (
                device_id,
                frame_counter_key,
                start_ms,
                end_ms,
                device_id,
                start_ms,
                end_ms,
                payload_key_ids,
            ),
        )
        return {
            str(key): {"value_count": int(count), "frame_value_multiset_md5": digest}
            for key, count, digest in cursor
        }


def _read_postgres_payload_digests(
    connection: Any,
    *,
    dev_eui: str,
    start_ms: int,
    end_ms: int,
) -> dict[str, dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            WITH payload AS (
                SELECT CASE
                         WHEN field.key = 'sum' THEN 'data_data_sum'
                         ELSE 'data_' || field.key
                       END AS key_name,
                       u.observed_at_ns, u.f_cnt,
                       CASE jsonb_typeof(field.value)
                         WHEN 'number'
                           THEN CASE
                             WHEN field.key LIKE 'messages_0_%%Version' THEN
                               's:' || length(trim_scale(
                                 (field.value #>> '{}')::numeric
                               )::text)::text || ':' || trim_scale(
                                 (field.value #>> '{}')::numeric
                               )::text
                             ELSE 'n:' || trim_scale(
                               (field.value #>> '{}')::numeric
                             )::text
                           END
                         WHEN 'string' THEN CASE
                           WHEN field.key IN ('sum', 'data_sum', 'datas_sum') THEN
                             's:' || length(regexp_replace(
                               field.value #>> '{}', '[[:space:]]', '', 'g'
                             ))::text || ':' || regexp_replace(
                               field.value #>> '{}', '[[:space:]]', '', 'g'
                             )
                           WHEN field.key = 'payload' THEN
                             's:' || length(upper(trim(
                               field.value #>> '{}'
                             )))::text || ':' || upper(trim(field.value #>> '{}'))
                           ELSE 's:' || length(field.value #>> '{}')::text || ':'
                             || (field.value #>> '{}')
                         END
                         WHEN 'boolean'
                           THEN 'b:' || (field.value #>> '{}')
                         ELSE 'j:' || field.value::text
                       END AS canonical_value
                FROM chirpstack.uplinks u
                CROSS JOIN LATERAL jsonb_each(u.object) AS field
                WHERE u.dev_eui = %s
                  AND u.observed_at_ns >= %s AND u.observed_at_ns < %s
                  AND u.f_cnt IS NOT NULL
                  AND u.sources @> ARRAY['influxdb']::text[]
                  AND jsonb_typeof(field.value) IN ('number', 'string', 'boolean')
            ), frame_values AS (
                SELECT key_name,
                       f_cnt::text || chr(31) || canonical_value AS value
                FROM payload
            )
            SELECT key_name, count(*),
                   md5(
                       count(*)::text || ':' ||
                       sum((
                         ('x' || substr(md5(value), 1, 16))::bit(64)::bigint
                       )::numeric)::text
                       || ':' ||
                       sum((
                         ('x' || substr(md5(value), 17, 16))::bit(64)::bigint
                       )::numeric)::text
                   )
            FROM frame_values
            GROUP BY key_name
            ORDER BY key_name
            """,
            (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000),
        )
        return {
            str(key): {"value_count": int(count), "frame_value_multiset_md5": digest}
            for key, count, digest in cursor
        }


def _frame_record(frame: FrameIdentity) -> dict[str, Any]:
    return {
        "timestamp_ms": frame.timestamp_ms,
        "observed_at": _format_timestamp(frame.timestamp_ms),
        "frame_counter": frame.frame_counter,
    }


def _parse_timestamp(value: str) -> int:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return int(parsed.timestamp() * 1_000)


def _format_timestamp(value: int) -> str:
    return (
        datetime.fromtimestamp(value / 1_000, timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _required_environment(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def main() -> int:
    """Run the read-only packet-identity audit and persist a credential-free report."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2026-01-22T00:00:00Z")
    parser.add_argument("--end", default=utc_now_iso())
    parser.add_argument("--tb-host", default="127.0.0.1")
    parser.add_argument("--tb-port", type=int, default=25432)
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument("--postgres-host", default="127.0.0.1")
    parser.add_argument("--postgres-port", type=int, default=15433)
    parser.add_argument("--postgres-db", default="ihv-cenic")
    parser.add_argument("--postgres-user", default="ihv-cenic")
    parser.add_argument("--postgres-password-env", default="POSTGRES_PASSWORD")
    parser.add_argument(
        "--device",
        action="append",
        default=[],
        help="Audit only this exact device name; repeat for multiple devices",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/sensor-store-parity.json"),
    )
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
        report = audit_sensor_store_parity(
            thingsboard_connection,
            postgres_connection,
            start_ms=_parse_timestamp(args.start),
            end_ms=_parse_timestamp(args.end),
            device_names=set(args.device) or None,
        )
        write_json(args.output, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return (
            0
            if report["all_counter_bearing_frames_match"]
            and report["all_decoded_payload_digests_match"]
            else 2
        )
    except (OSError, ValueError, psycopg2.Error) as error:
        print(f"Sensor store parity audit failed: {error}", file=sys.stderr)
        return 1
    finally:
        if thingsboard_connection is not None:
            thingsboard_connection.close()
        if postgres_connection is not None:
            postgres_connection.close()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "FrameIdentity",
    "MATCH_TOLERANCE_MS",
    "audit_sensor_store_parity",
    "match_frame_identities",
]
