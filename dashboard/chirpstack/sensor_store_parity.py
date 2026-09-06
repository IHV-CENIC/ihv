"""Audit retained LoRaWAN frame identities across ThingsBoard and Postgres.

Postgres historical frame metadata is sourced from InfluxDB, so this comparison detects
packet-level delivery differences between the two original ChirpStack integrations without
mistaking separately recorded sink timestamps for different radio frames.
"""

from __future__ import annotations

from typing import Any

from dashboard.chirpstack import sensor_store_frame_identity as frame_identity
from dashboard.chirpstack import sensor_store_payload_reads as payload_reads
from dashboard.influxdb.fleet_backfill_packets import integer_value, source_value_from_columns
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from scripts.time_helpers import format_unix_timestamp_ms, utc_now_iso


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
        thingsboard_frames = read_thingsboard_frames(
            thingsboard_connection,
            device_id=source["id"],
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_frames = read_postgres_frames(
            postgres_connection,
            dev_eui=dev_eui,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        matched, missing_postgres, missing_thingsboard = frame_identity.match_frame_identities(
            thingsboard_frames,
            postgres_frames,
        )
        thingsboard_payload = payload_reads.read_thingsboard_payload_digests(
            thingsboard_connection,
            device_id=source["id"],
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_payload = payload_reads.read_postgres_payload_digests(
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
                "thingsboard_only_frames": [
                    frame_identity.frame_identity_record(item) for item in missing_postgres
                ],
                "influx_postgres_only_frames": [
                    frame_identity.frame_identity_record(item) for item in missing_thingsboard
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
        "window_start": format_unix_timestamp_ms(start_ms),
        "window_end": format_unix_timestamp_ms(end_ms),
        "match_tolerance_ms": frame_identity.MATCH_TOLERANCE_MS,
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


def read_thingsboard_frames(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
    missing_value_key: int | None = None,
) -> list[frame_identity.FrameIdentity]:
    """Read frame identities, optionally only where one telemetry key is absent."""

    with connection.cursor() as cursor:
        if missing_value_key is None:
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
                    missing_value_key,
                    start_ms,
                    end_ms,
                ),
            )
        rows = list(cursor)
    frames: list[frame_identity.FrameIdentity] = []
    for timestamp_ms, *columns in rows:
        value = source_value_from_columns(columns)
        if value is None:
            continue
        try:
            frame_counter = integer_value(value)
        except ValueError as error:
            raise ValueError(f"non-integer ThingsBoard f_cnt at {timestamp_ms}") from error
        frames.append(frame_identity.FrameIdentity(int(timestamp_ms), frame_counter))
    return frames


def read_postgres_frames(
    connection: Any,
    *,
    dev_eui: str,
    start_ms: int,
    end_ms: int,
) -> list[frame_identity.FrameIdentity]:
    """Read one device's retained PostgreSQL frame identities for a window.

    Args:
        connection: Sensor-store database connection.
        dev_eui: Lowercase DevEUI.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.

    Returns:
        The frame identities, ordered by observation time.
    """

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
            frame_identity.FrameIdentity(int(timestamp_ms), int(counter))
            for timestamp_ms, counter in cursor
        ]


__all__ = [
    "audit_sensor_store_parity",
    "read_postgres_frames",
    "read_thingsboard_frames",
]
