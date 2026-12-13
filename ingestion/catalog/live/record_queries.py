"""Read the current JSON record that a live catalog write is about to replace.

The helper owns only the cursor query, not any mutation or audit policy. Callers provide
trusted table and key-column names selected by repository code.
"""

from __future__ import annotations

from typing import Any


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


__all__ = ["previous_record"]
