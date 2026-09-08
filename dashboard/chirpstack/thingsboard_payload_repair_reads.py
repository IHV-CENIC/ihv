"""Read exact packet identities and typed values for PostgreSQL payload repairs.

This owner retains bounded SQL, cursor lifetime, and source-value validation. Reconciliation
selects devices and keys, approves the plan, and verifies the result after writes.
"""

from __future__ import annotations

import math
from typing import Any

from dashboard.chirpstack.payload_scalars import ScalarValue, is_scalar_value
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity
from dashboard.chirpstack import thingsboard_payload_repair_plan as repair_plan
from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns


def _validated_scalar(value: object, *, key: str, timestamp_ms: int) -> ScalarValue:
    """Require one repairable scalar, naming the key and timestamp on rejection.

    A non-finite float is rejected separately, because JSON cannot carry it and the
    repair would store a value the source could never round-trip.

    Args:
        value: Value read from ThingsBoard.
        key: Telemetry key being repaired.
        timestamp_ms: Observation time in Unix milliseconds.

    Returns:
        The validated scalar.

    Raises:
        ValueError: If the value is non-finite or not a scalar.
    """

    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"non-finite ThingsBoard value for {key} at {timestamp_ms}")
    if is_scalar_value(value):
        return value
    raise ValueError(f"non-scalar ThingsBoard value for {key} at {timestamp_ms}")


def read_thingsboard_scalar_values(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    key: str,
    start_ms: int,
    end_ms: int,
) -> dict[FrameIdentity, ScalarValue]:
    """Read one typed ThingsBoard scalar keyed by its exact packet identity."""

    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = %s", (key,))
        row = cursor.fetchone()
        if row is None:
            raise ValueError(f"ThingsBoard has no telemetry key {key}")
        value_key = int(row[0])
        cursor.execute(
            """
            SELECT value.ts, COALESCE(counter.long_v, counter.dbl_v::bigint),
                   value.dbl_v, value.long_v, value.str_v, value.bool_v
            FROM ts_kv value
            JOIN ts_kv counter
              ON counter.entity_id = value.entity_id
             AND counter.ts = value.ts
             AND counter.key = %s
            WHERE value.entity_id = %s AND value.key = %s
              AND value.ts >= %s AND value.ts < %s
            ORDER BY value.ts
            """,
            (frame_counter_key, device_id, value_key, start_ms, end_ms),
        )
        rows = list(cursor)

    values: dict[FrameIdentity, ScalarValue] = {}
    for timestamp_ms, frame_counter, *columns in rows:
        source_value = source_value_from_columns(columns)
        if source_value is None:
            raise ValueError(f"malformed ThingsBoard value for {key} at {timestamp_ms}")
        identity = FrameIdentity(int(timestamp_ms), int(frame_counter))
        if identity in values:
            raise ValueError(f"duplicate ThingsBoard packet value for {key}: {identity}")
        values[identity] = _validated_scalar(
            source_value.value,
            key=key,
            timestamp_ms=int(timestamp_ms),
        )
    return values


def read_postgres_payload_rows(
    connection: Any,
    *,
    dev_eui: str,
    object_key: str,
    start_ms: int,
    end_ms: int,
) -> list[repair_plan.PostgresPayloadRow]:
    """Read exact packet identities and one selected PostgreSQL payload field."""

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT deduplication_id, observed_at_ns, f_cnt,
                   object ? %s, object -> %s
            FROM chirpstack.uplinks
            WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
              AND f_cnt IS NOT NULL
              AND sources @> ARRAY['influxdb']::text[]
            ORDER BY observed_at_ns
            """,
            (
                object_key,
                object_key,
                dev_eui,
                start_ms * 1_000_000,
                end_ms * 1_000_000,
            ),
        )
        return [
            repair_plan.PostgresPayloadRow(
                identity=FrameIdentity(int(observed_at_ns) // 1_000_000, int(frame_counter)),
                deduplication_id=str(deduplication_id),
                observed_at_ns=int(observed_at_ns),
                has_value=bool(has_value),
                value=value,
            )
            for deduplication_id, observed_at_ns, frame_counter, has_value, value in cursor
        ]


__all__ = ["read_postgres_payload_rows", "read_thingsboard_scalar_values"]
