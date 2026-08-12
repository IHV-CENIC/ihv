"""Read bounded Dragino numeric history through merged ThingsBoard cursors."""

from __future__ import annotations

import heapq
from collections.abc import Iterator
from typing import Any

from dashboard.influxdb.dragino_numeric_planning import NUMERIC_KEYS


NumericSourceRow = tuple[str, int, object, object, object, object]


def numeric_source_key_ids(connection: Any) -> dict[int, str]:
    """Resolve only numeric payload keys plus packet-correlation keys.

    Args:
        connection: Open psycopg-compatible ThingsBoard database connection.

    Returns:
        Database key IDs mapped to their canonical telemetry names.
    """

    requested = sorted(NUMERIC_KEYS | {"f_cnt", "f_port"})
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT key_id, key FROM key_dictionary WHERE key = ANY(%s)",
            (requested,),
        )
        return dict(cursor.fetchall())


def stream_numeric_rows(
    connection: Any,
    *,
    device_id: str,
    key_ids: dict[int, str],
    start_ms: int,
    end_ms: int,
) -> Iterator[NumericSourceRow]:
    """Yield merged key streams through server-side cursors.

    Args:
        connection: Open psycopg-compatible ThingsBoard database connection.
        device_id: ThingsBoard entity UUID text.
        key_ids: Numeric and packet-correlation key IDs to stream.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.

    Yields:
        Typed-column rows ordered by timestamp and telemetry key.
    """

    cursors = []
    try:
        streams = []
        for key_id, key in sorted(key_ids.items()):
            cursor = connection.cursor(name=f"numeric_{device_id.replace('-', '')}_{key_id}")
            cursor.itersize = 20_000
            cursor.execute(
                """
                SELECT %s, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                FROM ts_kv t
                WHERE t.entity_id = %s AND t.key = %s
                  AND t.ts >= %s AND t.ts <= %s
                ORDER BY t.ts
                """,
                (key, device_id, key_id, start_ms, end_ms),
            )
            cursors.append(cursor)
            streams.append(iter(cursor))
        yield from heapq.merge(*streams, key=lambda row: (row[1], row[0]))
    finally:
        for cursor in cursors:
            cursor.close()


__all__ = ["NumericSourceRow", "numeric_source_key_ids", "stream_numeric_rows"]
