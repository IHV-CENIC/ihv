"""Read canonically comparable payload values from the retained sensor stores."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from sensors.chirpstack import sensor_store_payload_queries as queries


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
            queries.THINGSBOARD_PAYLOAD_DIGESTS,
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
            queries.POSTGRES_PAYLOAD_DIGESTS,
            (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000),
        )
        return {
            str(key): {"value_count": int(count), "frame_value_multiset_md5": digest}
            for key, count, digest in cursor
        }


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
            queries.THINGSBOARD_PAYLOAD_VALUES,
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
            queries.POSTGRES_PAYLOAD_VALUES,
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
