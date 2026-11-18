"""Read current JSON records needed by live catalog persistence owners.

The helpers centralize connection and cursor query mechanics without owning any mutation or
audit policy. Callers provide trusted table and key-column names selected by repository code.
"""

from __future__ import annotations

from typing import Any


def load_related_records(
    connection: Any,
    schema: str,
    table: str,
    dataset_id: str,
) -> list[dict[str, Any]]:
    """Load JSON records associated with one dataset.

    Args:
        connection: Open Postgres connection used for the lookup.
        schema: Trusted live catalog schema name.
        table: Trusted related-record table name.
        dataset_id: Dataset whose records should be returned.

    Returns:
        Stored payloads in stable database order.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            f"select record from {schema}.{table} where dataset_id = %s order by 1",
            (dataset_id,),
        )
        rows = cursor.fetchall()
    return [dict(row[0]) for row in rows]


def previous_record(
    cursor: Any,
    schema: str,
    table: str,
    key_columns: tuple[str, ...],
    key_values: tuple[str, ...],
) -> dict[str, Any] | None:
    """Load one prior JSON record by its repository-defined key columns.

    Args:
        cursor: Open database cursor participating in the caller's transaction.
        schema: Trusted live catalog schema name.
        table: Trusted catalog table name.
        key_columns: Trusted key columns in parameter order.
        key_values: Values corresponding to ``key_columns``.

    Returns:
        The stored payload, or ``None`` when no row matches.

    Raises:
        ValueError: If the number of key columns and values differs.
    """

    if len(key_columns) != len(key_values):
        raise ValueError(
            f"{table} lookup expected {len(key_columns)} key(s), got {len(key_values)}"
        )
    where_clause = " and ".join(f"{column} = %s" for column in key_columns)
    cursor.execute(
        f"select record from {schema}.{table} where {where_clause}",
        key_values,
    )
    row = cursor.fetchone()
    return dict(row[0]) if row else None


__all__ = ["load_related_records", "previous_record"]
