"""Open UUID-aware PostgreSQL connections for local-archive repositories."""

from __future__ import annotations

from typing import Any


def open_postgres_connection(dsn: str) -> Any:
    """Open one bounded PostgreSQL connection and register UUID adaptation.

    Args:
        dsn: PostgreSQL data-source name for the archive or ChirpStack core database.

    Returns:
        Open psycopg2 connection with a ten-second connection timeout.
    """

    import psycopg2
    from psycopg2.extras import register_uuid

    connection = psycopg2.connect(dsn, connect_timeout=10)
    register_uuid(conn_or_curs=connection)
    return connection


__all__ = ["open_postgres_connection"]
