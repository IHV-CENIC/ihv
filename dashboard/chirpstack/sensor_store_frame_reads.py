"""Read retained ThingsBoard and PostgreSQL radio-frame identities."""

from __future__ import annotations

from typing import Any

from dashboard.chirpstack import sensor_store_frame_identity as frame_identity
from dashboard.influxdb.fleet_backfill_packets import integer_value, source_value_from_columns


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


__all__ = ["read_postgres_frames", "read_thingsboard_frames"]
