"""Adapt JSON-compatible values for repository Postgres writes."""

from __future__ import annotations


def json_adapter(value: object) -> object:
    """Wrap a JSON-compatible value for the required psycopg2 driver.

    Args:
        value: Mapping, sequence, or scalar persisted in a JSON/JSONB column.

    Returns:
        The packaged psycopg2 ``Json`` adapter for ``value``.
    """

    from psycopg2.extras import Json

    return Json(value)


__all__ = ["json_adapter"]
