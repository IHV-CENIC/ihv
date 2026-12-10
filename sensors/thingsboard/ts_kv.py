"""Read ThingsBoard ``ts_kv`` telemetry: typed values and telemetry key IDs.

ThingsBoard stores each telemetry value in exactly one of the typed columns ``dbl_v``,
``long_v``, ``str_v``, and ``bool_v`` of ``ts_kv``. It names each key by an integer ID from
``key_dictionary``. This module owns both contracts. A query selects ``value_columns(alias)``,
and ``source_value_from_columns`` decodes the same columns in the same order. The ChirpStack
reconciliation, the InfluxDB backfills, and the sensor diagnostics read ThingsBoard through it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, cast

from common.values.numeric_values import exact_int

_COLUMN_KINDS = (
    ("dbl_v", "float"),
    ("long_v", "integer"),
    ("str_v", "string"),
    ("bool_v", "boolean"),
)
VALUE_COLUMNS = tuple(column for column, _kind in _COLUMN_KINDS)
FRAME_COUNTER_KEY = "f_cnt"
FRAME_PORT_KEY = "f_port"


@dataclass(frozen=True)
class SourceValue:
    """Preserve a typed ThingsBoard database value.

    Attributes:
        value: Value retained in the populated ThingsBoard telemetry column.
        kind: Storage column kind: ``float``, ``integer``, ``string``, or ``boolean``.
    """

    value: object
    kind: str


def value_columns(alias: str | None = None) -> str:
    """Return the typed value columns for a SELECT list, in decode order.

    Args:
        alias: The ``ts_kv`` table alias, or ``None`` for unqualified column names.

    Returns:
        The comma-separated ``VALUE_COLUMNS``, each qualified by ``alias`` when one is
        given. Alias ``t`` gives ``t.dbl_v, t.long_v, t.str_v, t.bool_v``.
    """

    prefix = f"{alias}." if alias else ""
    return ", ".join(prefix + column for column in VALUE_COLUMNS)


def source_value_from_columns(columns: Sequence[object]) -> SourceValue | None:
    """Return the single populated ThingsBoard value column and its storage type.

    Args:
        columns: Values in ``VALUE_COLUMNS`` order, as ``value_columns`` selects them.

    Returns:
        The typed value, or ``None`` unless exactly one storage column is populated.
    """

    populated = [
        (kind, value)
        for (_column, kind), value in zip(_COLUMN_KINDS, columns)
        if value is not None
    ]
    if len(populated) != 1:
        return None
    kind, value = populated[0]
    return SourceValue(value=value, kind=kind)


def integer_value(value: SourceValue) -> int:
    """Convert a numeric ThingsBoard value to an exact integer.

    Args:
        value: Typed ThingsBoard value expected to represent an integer.

    Returns:
        Exact integer value.

    Raises:
        ValueError: If the value is non-finite or has a fractional component.
    """

    number = float(cast(Any, value.value))
    integer = exact_int(number)
    if integer is None:
        raise ValueError(f"expected integer telemetry, found {value.value!r}")
    return integer


def _read_key_ids(
    connection: Any, keys: Iterable[str], *, payload_keys: bool
) -> dict[str, int]:
    """Read the key IDs of the named keys, and of every payload key when asked.

    Args:
        connection: Open ThingsBoard database connection.
        keys: Telemetry key names.
        payload_keys: Whether to also read every decoded payload (``data_*``) key.

    Returns:
        Each known key name mapped to its key ID, in database row order.
    """

    condition = "key LIKE 'data_%%' OR key = ANY(%s)" if payload_keys else "key = ANY(%s)"
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT key_id, key FROM key_dictionary WHERE {condition}",
            (sorted(set(keys)),),
        )
        rows = cursor.fetchall()
    return {str(key): int(key_id) for key_id, key in rows}


def key_ids(connection: Any, keys: Iterable[str]) -> dict[str, int]:
    """Read the telemetry key ID of each named key that ThingsBoard knows.

    Args:
        connection: Open ThingsBoard database connection.
        keys: Telemetry key names.

    Returns:
        Each known key name mapped to its key ID. Unknown names are absent.
    """

    return _read_key_ids(connection, keys, payload_keys=False)


def key_id(connection: Any, key: str) -> int:
    """Read the telemetry key ID of one key that must exist.

    Args:
        connection: Open ThingsBoard database connection.
        key: Telemetry key name.

    Returns:
        The key ID.

    Raises:
        ValueError: If ThingsBoard has no telemetry key with that name.
    """

    found = key_ids(connection, (key,))
    if key not in found:
        raise ValueError(f"ThingsBoard has no {key} telemetry key")
    return found[key]


def frame_counter_key_id(connection: Any) -> int:
    """Read the key ID of the LoRaWAN frame counter, which packet reads join on.

    Args:
        connection: Open ThingsBoard database connection.

    Returns:
        The ``f_cnt`` telemetry key ID.

    Raises:
        ValueError: If ThingsBoard has no ``f_cnt`` telemetry key.
    """

    return key_id(connection, FRAME_COUNTER_KEY)


def payload_key_ids(connection: Any) -> dict[str, int]:
    """Read the key ID of every decoded payload key, which are the ``data_*`` keys.

    Args:
        connection: Open ThingsBoard database connection.

    Returns:
        Each payload key name mapped to its key ID, in database row order.
    """

    return _read_key_ids(connection, (), payload_keys=True)


def packet_key_ids(connection: Any) -> list[int]:
    """Read the key IDs that make up one ThingsBoard packet.

    A packet is the decoded payload keys plus the ``f_cnt`` and ``f_port`` keys that
    correlate them with a LoRaWAN frame.

    Args:
        connection: Open ThingsBoard database connection.

    Returns:
        The key IDs, in database row order.
    """

    keys = (FRAME_COUNTER_KEY, FRAME_PORT_KEY)
    return list(_read_key_ids(connection, keys, payload_keys=True).values())


__all__ = [
    "FRAME_COUNTER_KEY",
    "FRAME_PORT_KEY",
    "SourceValue",
    "VALUE_COLUMNS",
    "frame_counter_key_id",
    "integer_value",
    "key_id",
    "key_ids",
    "packet_key_ids",
    "payload_key_ids",
    "source_value_from_columns",
    "value_columns",
]
