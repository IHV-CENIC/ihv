"""Shared value contracts for Field Capture's PostGIS persistence owners.

The aggregate repository, media-job repository, and API error handling share these types
without importing one another. This keeps psycopg-specific JSON adaptation and not-found
semantics at the database boundary rather than in API or worker orchestration.
"""

from __future__ import annotations


class FieldCaptureNotFoundError(LookupError):
    """Signal that the authenticated caller cannot access the requested persistence record."""


def json_adapter(value: object) -> object:
    """Wrap a JSON-compatible value for Field Capture's required psycopg2 connection.

    Args:
        value: Mapping, sequence, or scalar persisted in a JSON/JSONB database column.

    Returns:
        The packaged psycopg2 ``Json`` adapter for ``value``.
    """

    from psycopg2.extras import Json

    return Json(value)


__all__ = ["FieldCaptureNotFoundError", "json_adapter"]
