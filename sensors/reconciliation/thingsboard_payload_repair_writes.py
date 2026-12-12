"""Apply approved ThingsBoard scalar repairs in one PostgreSQL transaction.

The reconciler owns approval and post-write verification. This module owns batch
serialization, exact packet guards, and rollback when an approved row is not updated.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from psycopg2.extras import execute_values

from sensors.reconciliation import thingsboard_payload_repair_plan as repair_plan
from common.postgres.json_adapter import json_adapter


_WRITE_BATCH_SIZE = 2_000

_REPAIR_STATEMENT = """
    WITH repairs (
        deduplication_id, observed_at_ns, frame_counter,
        object_key, field_value
    ) AS (VALUES %s)
    UPDATE chirpstack.uplinks AS uplink
    SET object = uplink.object || jsonb_build_object(
            repairs.object_key, repairs.field_value
        ),
        sources = (
            SELECT array_agg(DISTINCT source ORDER BY source)
            FROM unnest(
                uplink.sources || ARRAY['thingsboard_reconciled']::text[]
            ) AS source
        ),
        updated_at = now()
    FROM repairs
    WHERE uplink.deduplication_id = repairs.deduplication_id
      AND uplink.observed_at_ns = repairs.observed_at_ns
      AND uplink.f_cnt = repairs.frame_counter
      AND NOT (uplink.object ? repairs.object_key)
    RETURNING uplink.deduplication_id
    """

_REPAIR_TEMPLATE = "(%s::uuid, %s::bigint, %s::bigint, %s::text, %s::jsonb)"


def apply_postgres_payload_repairs(
    connection: Any,
    candidates: Sequence[repair_plan.PostgresPayloadRepairCandidate],
) -> int:
    """Atomically add every approved field while refusing existing-key overwrites.

    The whole run shares one transaction, so a failure part way through leaves no
    partially repaired rows behind.

    Args:
        connection: Sensor-store database connection.
        candidates: Approved field additions.

    Returns:
        The number of rows the repair changed.

    Raises:
        ValueError: If a batch changed fewer rows than it carried.
    """

    written = 0
    with connection:
        with connection.cursor() as cursor:
            for offset in range(0, len(candidates), _WRITE_BATCH_SIZE):
                batch = candidates[offset : offset + _WRITE_BATCH_SIZE]
                written += _apply_repair_batch(cursor, batch)
    return written


def _apply_repair_batch(
    cursor: Any,
    batch: Sequence[repair_plan.PostgresPayloadRepairCandidate],
) -> int:
    """Apply one batch and require every candidate in it to land.

    The statement skips a row whose object already carries the key, so it can never
    overwrite a decoded value. A short result therefore means the source moved since
    the plan was made, and the run stops rather than reporting a partial repair.

    Args:
        cursor: Open cursor inside the caller's transaction.
        batch: Approved field additions for this batch.

    Returns:
        The number of rows this batch changed.

    Raises:
        ValueError: If fewer rows changed than the batch carried.
    """

    rows = [
        (
            item.deduplication_id,
            item.observed_at_ns,
            item.frame_counter,
            item.object_key,
            json_adapter(item.value),
        )
        for item in batch
    ]
    updated = execute_values(
        cursor,
        _REPAIR_STATEMENT,
        rows,
        template=_REPAIR_TEMPLATE,
        page_size=_WRITE_BATCH_SIZE,
        fetch=True,
    )
    if len(updated) != len(batch):
        raise ValueError(
            "PostgreSQL payload repair changed concurrently: "
            f"expected {len(batch)} updates, wrote {len(updated)}"
        )
    return len(updated)


__all__ = ["apply_postgres_payload_repairs"]
