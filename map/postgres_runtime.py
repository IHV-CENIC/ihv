"""Share lifecycle primitives for map-owned PostgreSQL repositories."""

from __future__ import annotations

from collections.abc import Callable
from threading import Lock
from typing import Any, Protocol, TypeVar


_PostgresSettingsT_co = TypeVar("_PostgresSettingsT_co", covariant=True)
_PostgresSettingsT = TypeVar("_PostgresSettingsT")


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


class ReconnectablePostgresRepository:
    """Share locked connection replacement and closure across map repositories.

    Service repositories provide their initial connection, optional reconnect factory, and
    lock as dataclass fields. This base owns only closed-state detection and process-level
    connection lifecycle; SQL, transaction retry, settings, and schema policy remain with each
    repository.

    Attributes:
        _connection: Current psycopg2-compatible connection.
        _reconnect: Optional factory for replacing a closed connection.
        _lock: Lock shared with repository operations that require connection stability.
    """

    _connection: Any
    _reconnect: Callable[[], Any] | None
    _lock: Lock

    @property
    def connection(self) -> Any:
        """Return the current connection, replacing it once after observed closure.

        Returns:
            Current open connection, or the original closed connection when no reconnect
            factory was configured.
        """

        if not self._connection_is_closed(self._connection) or self._reconnect is None:
            return self._connection
        with self._lock:
            return self._ensure_connection_locked()

    def _ensure_connection_locked(self) -> Any:
        """Return a live connection while the caller holds the repository lock.

        Returns:
            Current connection, replaced through the configured factory when it was closed.
        """

        if self._connection_is_closed(self._connection) and self._reconnect is not None:
            self._connection = self._reconnect()
        return self._connection

    @staticmethod
    def _connection_is_closed(connection: Any) -> bool:
        """Return whether a psycopg2-compatible connection reports itself closed.

        Args:
            connection: Connection or test double exposing an optional ``closed`` value.

        Returns:
            ``True`` when the connection's closed state is truthy.
        """

        return bool(getattr(connection, "closed", False))

    def close(self) -> None:
        """Close the process-owned connection when it is still open."""

        if not self._connection_is_closed(self._connection):
            self._connection.close()


class _PostgresBackedSettings(Protocol[_PostgresSettingsT_co]):
    """Expose service-specific PostgreSQL settings to the migration bootstrap.

    Attributes:
        postgres: Repository-specific PostgreSQL settings nested in the service contract.
    """

    @property
    def postgres(self) -> _PostgresSettingsT_co:
        """Return the repository-specific PostgreSQL settings."""


def open_postgres_connection(
    settings: PostgresConnectionSettings,
    *,
    application_name: str | None = None,
    connect_timeout: int | None = None,
    statement_timeout_ms: int | None = None,
    lock_timeout_ms: int | None = None,
) -> object:
    """Open one UUID-enabled psycopg connection from structural settings.

    Args:
        settings: Validated host, port, database, user, and password values.
        application_name: Optional PostgreSQL client label for runtime observability.
        connect_timeout: Optional connection timeout in seconds.
        statement_timeout_ms: Optional server-side statement deadline in milliseconds.
        lock_timeout_ms: Optional server-side lock-wait deadline in milliseconds.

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
    session_options: list[str] = []
    for name, value in (
        ("statement_timeout", statement_timeout_ms),
        ("lock_timeout", lock_timeout_ms),
    ):
        if value is None:
            continue
        if value <= 0:
            raise ValueError(f"{name} must be positive")
        session_options.extend(("-c", f"{name}={value}"))
    if session_options:
        connection_kwargs["options"] = " ".join(session_options)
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


def initialize_repository_from_environment(
    *,
    settings_factory: Callable[[], _PostgresBackedSettings[_PostgresSettingsT]],
    repository_factory: Callable[[_PostgresSettingsT], InitializableRepository],
) -> None:
    """Construct and initialize one service repository from its environment settings.

    Service entrypoints supply their direct settings and repository factories. This owner
    selects the nested PostgreSQL settings and delegates the established initialize/always-
    close lifecycle without coupling service-specific schemas or connection policy.

    Args:
        settings_factory: Zero-argument loader for validated service settings containing a
            ``postgres`` field.
        repository_factory: Constructor accepting that service's PostgreSQL settings.

    Returns:
        ``None`` after repository initialization and closure complete.

    Raises:
        Exception: Propagates settings, construction, or initialization failures. Constructed
            repositories are closed when initialization begins.
    """

    settings = settings_factory()
    initialize_repository(repository_factory(settings.postgres))


__all__ = [
    "ReconnectablePostgresRepository",
    "initialize_repository",
    "initialize_repository_from_environment",
    "open_postgres_connection",
]
