"""Read canonically comparable payload values from the retained sensor stores."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any


FrameValueKey = tuple[int, int]
PayloadValues = Mapping[FrameValueKey, Sequence[str]]
PayloadValuesByKey = dict[str, dict[FrameValueKey, list[str]]]


def canonical_thingsboard_payload_key(key: str) -> str:
    """Return the report key shared with an equivalent PostgreSQL payload field."""

    return "data_data_sum" if key == "data_sum" else key


def canonical_postgres_payload_key(key: str) -> str:
    """Return the report key shared with an equivalent ThingsBoard telemetry key."""

    return "data_data_sum" if key == "sum" else f"data_{key}"


def postgres_payload_raw_keys(canonical_key: str) -> tuple[str, ...]:
    """Return PostgreSQL field aliases represented by one canonical report key."""

    if canonical_key == "data_data_sum":
        return ("sum", "data_sum")
    if not canonical_key.startswith("data_"):
        raise ValueError(f"payload key is not canonical: {canonical_key}")
    return (canonical_key.removeprefix("data_"),)


def read_thingsboard_payload_digests(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
) -> dict[str, dict[str, Any]]:
    """Read per-key ThingsBoard payload multiset digests for one device window."""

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


def read_postgres_payload_digests(
    connection: Any,
    *,
    dev_eui: str,
    start_ms: int,
    end_ms: int,
) -> dict[str, dict[str, Any]]:
    """Read per-key PostgreSQL payload multiset digests for one device window."""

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


_CANONICAL_VALUE_STATEMENT = """
            SELECT t.ts, COALESCE(counter.long_v, counter.dbl_v::bigint), kd.key,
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
            JOIN ts_kv counter
              ON counter.entity_id = t.entity_id
             AND counter.ts = t.ts
             AND counter.key = %s
            WHERE t.entity_id = %s AND t.ts >= %s AND t.ts < %s
              AND t.key = ANY(%s)
            ORDER BY t.ts, kd.key
    """


def read_thingsboard_payload_values(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    canonical_keys: set[str],
    start_ms: int,
    end_ms: int,
) -> PayloadValuesByKey:
    """Read frame-keyed canonical ThingsBoard values for selected payload keys.

    Args:
        connection: ThingsBoard database connection.
        device_id: ThingsBoard entity identifier.
        frame_counter_key: Telemetry key ID storing the LoRaWAN frame counter.
        canonical_keys: Canonical report keys to read.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.

    Returns:
        Canonical values keyed by report key and then by frame identity. A key with no
        matching telemetry key is absent.
    """

    with connection.cursor() as cursor:
        key_ids = _selected_payload_key_ids(cursor, canonical_keys)
        if not key_ids:
            return {}
        cursor.execute(
            _CANONICAL_VALUE_STATEMENT,
            (frame_counter_key, device_id, start_ms, end_ms, key_ids),
        )
        return _collected_payload_values(
            cursor,
            canonical_key=canonical_thingsboard_payload_key,
            skip_null=True,
        )


def _selected_payload_key_ids(cursor: Any, canonical_keys: set[str]) -> list[int]:
    """Resolve the telemetry key IDs behind the requested canonical report keys.

    ThingsBoard stores several raw key names under one canonical report key, so the
    dictionary is read first and every raw name that maps onto a requested key is kept.

    Args:
        cursor: Open cursor.
        canonical_keys: Canonical report keys to read.

    Returns:
        The telemetry key IDs to select, which is empty when none match.
    """

    cursor.execute("SELECT key_id, key FROM key_dictionary WHERE key LIKE 'data_%%'")
    return [
        int(key_id)
        for key_id, key in cursor
        if canonical_thingsboard_payload_key(str(key)) in canonical_keys
    ]


def _collected_payload_values(
    cursor: Any,
    *,
    canonical_key: Callable[[str], str],
    skip_null: bool,
) -> PayloadValuesByKey:
    """Collect the encoded rows into canonical values keyed by report key and frame.

    ThingsBoard skips rows with no encoded value. PostgreSQL retains every selected row.
    Each reader supplies its raw-key mapping; grouping preserves row order and duplicates.

    Args:
        cursor: Cursor holding the executed canonical-value query.
        canonical_key: Store-specific mapping from raw key to report key.
        skip_null: Whether to omit rows whose encoded value is null.

    Returns:
        Canonical values keyed by report key and then by frame identity.
    """

    values: PayloadValuesByKey = defaultdict(lambda: defaultdict(list))
    for timestamp_ms, frame_counter, raw_key, canonical_value in cursor:
        if skip_null and canonical_value is None:
            continue
        frame_key = (int(timestamp_ms), int(frame_counter))
        values[canonical_key(str(raw_key))][frame_key].append(str(canonical_value))
    return {key: dict(by_timestamp) for key, by_timestamp in values.items()}


def read_postgres_payload_values(
    connection: Any,
    *,
    dev_eui: str,
    canonical_keys: set[str],
    start_ms: int,
    end_ms: int,
) -> PayloadValuesByKey:
    """Read frame-keyed canonical PostgreSQL values for selected payload keys."""

    raw_keys = sorted(
        {
            raw_key
            for canonical_key in canonical_keys
            for raw_key in postgres_payload_raw_keys(canonical_key)
        }
    )
    if not raw_keys:
        return {}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.observed_at_ns / 1000000, u.f_cnt, field.key,
                   CASE jsonb_typeof(field.value)
                     WHEN 'number' THEN CASE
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
                     WHEN 'boolean' THEN 'b:' || (field.value #>> '{}')
                     ELSE 'j:' || field.value::text
                   END AS canonical_value
            FROM chirpstack.uplinks u
            CROSS JOIN LATERAL jsonb_each(u.object) AS field
            WHERE u.dev_eui = %s
              AND u.observed_at_ns >= %s AND u.observed_at_ns < %s
              AND u.f_cnt IS NOT NULL
              AND u.sources @> ARRAY['influxdb']::text[]
              AND field.key = ANY(%s)
            ORDER BY u.observed_at_ns, field.key
            """,
            (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000, raw_keys),
        )
        return _collected_payload_values(
            cursor,
            canonical_key=canonical_postgres_payload_key,
            skip_null=False,
        )


__all__ = [
    "FrameValueKey",
    "PayloadValues",
    "PayloadValuesByKey",
    "canonical_postgres_payload_key",
    "canonical_thingsboard_payload_key",
    "postgres_payload_raw_keys",
    "read_postgres_payload_digests",
    "read_postgres_payload_values",
    "read_thingsboard_payload_digests",
    "read_thingsboard_payload_values",
]
