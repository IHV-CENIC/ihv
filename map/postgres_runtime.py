"""Share lifecycle primitives for map-owned PostgreSQL repositories."""

from __future__ import annotations

from typing import Any, Protocol


class InitializableRepository(Protocol):
    """Repository surface required by additive schema init containers."""

    def initialize(self) -> None:
        """Create or update the repository-owned schema."""

    def close(self) -> None:
        """Release the process-owned database connection."""


class PostgresConnectionSettings(Protocol):
    """Structural connection settings shared by map services."""

    @property
    def host(self) -> str: ...

    @property
    def port(self) -> int: ...

    @property
    def database(self) -> str: ...

    @property
    def user(self) -> str: ...

    @property
    def password(self) -> str: ...


def open_postgres_connection(
    settings: PostgresConnectionSettings,
    *,
    application_name: str | None = None,
    connect_timeout: int | None = None,
) -> object:
    """Open one UUID-enabled psycopg connection from structural settings.

    Args:
        settings: Validated host, port, database, user, and password values.
        application_name: Optional PostgreSQL client label for runtime observability.
        connect_timeout: Optional connection timeout in seconds.

    Returns:
        Open psycopg2 connection with UUID parameter/result adaptation registered.
    """

    import psycopg2
    from psycopg2.extras import register_uuid

    connection_kwargs: dict[str, Any] = {
        "host": settings.host,
        "port": settings.port,
        "dbname": settings.database,
        "user": settings.user,
        "password": settings.password,
    }
    if application_name is not None:
        connection_kwargs["application_name"] = application_name
    if connect_timeout is not None:
        connection_kwargs["connect_timeout"] = connect_timeout
    connection = psycopg2.connect(**connection_kwargs)
    register_uuid(conn_or_curs=connection)
    return connection


def initialize_repository(repository: InitializableRepository) -> None:
    """Initialize one repository and always release its connection.

    Args:
        repository: Service-specific repository owning an additive schema initializer.

    Returns:
        ``None`` after schema initialization completes.

    Raises:
        Exception: Propagates initialization failures after closing the repository.
    """

    try:
        repository.initialize()
    finally:
        repository.close()


__all__ = ["initialize_repository", "open_postgres_connection"]
