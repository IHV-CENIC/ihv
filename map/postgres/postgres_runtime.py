"""Share settings and lifecycle primitives for map-owned PostgreSQL repositories."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from threading import Lock
from typing import Any, Protocol

from common.config.environment import bounded_int_env, required_text_env


@dataclass(frozen=True)
class PostgresSettings:
    """Hold the PostgreSQL connection fields shared by map services.

    Attributes:
        host: PostgreSQL service hostname.
        port: PostgreSQL TCP port.
        database: Database name supplied to psycopg.
        user: Database login role.
        password: Database login password.
    """

    host: str
    port: int
    database: str
    user: str
    password: str


class InitializableRepository(Protocol):
    """Repository surface required by additive schema init containers."""

    def initialize(self) -> None:
        """Create or update the repository-owned schema."""

    def close(self) -> None:
        """Release the process-owned database connection."""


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
        _replacements: Number of closed connections that the reconnect factory replaced.
    """

    _connection: Any
    _reconnect: Callable[[], Any] | None
    _lock: Lock
    _replacements: int = 0

    @property
    def connection(self) -> Any:
        """Return the current connection, replacing it once after observed closure.

        Returns:
            Current open connection, or the original closed connection when no reconnect
            factory was configured.
        """

        if not self._connection_is_replaceable():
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
            self._replacements += 1
        return self._connection

    def connection_generation(self) -> int:
        """Return the generation of the connection that the next ``connection`` access uses.

        The first connection has generation 0. The generation grows by one when the current
        connection closes and a reconnect factory exists, because the next access then opens a
        new connection. A connection that lost its server reports itself closed only after a
        query fails on it. So a drop during an operation changes the generation, but a failure
        on an open connection, such as a statement timeout, does not. The replacement of a
        closed connection does not change the generation.

        This method does not take the lock, so it does not wait for a reconnect.

        Returns:
            Generation of the connection that the next access uses.
        """

        # Read the replacement count first. A replacement between the two reads then gives a
        # generation that is one too low, never one too high.
        replacements = self._replacements
        return replacements + int(self._connection_is_replaceable())

    def _connection_is_replaceable(self) -> bool:
        """Return whether the current connection is closed and a reconnect factory exists.

        Returns:
            ``True`` when the next ``connection`` access opens a new connection.
        """

        return self._reconnect is not None and self._connection_is_closed(self._connection)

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


class _PostgresBackedSettings(Protocol):
    """Expose canonical PostgreSQL settings to the migration bootstrap.

    Attributes:
        postgres: Repository-specific PostgreSQL settings nested in the service contract.
    """

    @property
    def postgres(self) -> PostgresSettings:
        """Return the repository-specific PostgreSQL settings."""


def postgres_settings_from_environment(
    prefix: str,
    environ: Mapping[str, str],
    *,
    error_type: type[Exception] = ValueError,
) -> PostgresSettings:
    """Decode one map service's prefixed PostgreSQL environment contract.

    Args:
        prefix: Environment-variable prefix before ``_HOST``, ``_PORT``, ``_DATABASE``,
            ``_USER``, and ``_PASSWORD``.
        environ: Environment values to decode without consulting process globals.
        error_type: Service-specific exception class for missing, malformed, or out-of-range
            values.

    Returns:
        Validated shared PostgreSQL connection settings. An absent port selects ``5432``.

    Raises:
        Exception: ``error_type`` when a required field is absent or the port is invalid.
    """

    required = partial(
        required_text_env,
        environ=environ,
        error_type=error_type,
    )

    return PostgresSettings(
        host=required(f"{prefix}_HOST"),
        port=bounded_int_env(
            f"{prefix}_PORT",
            default=5432,
            minimum=1,
            maximum=65535,
            environ=environ,
            error_type=error_type,
        ),
        database=required(f"{prefix}_DATABASE"),
        user=required(f"{prefix}_USER"),
        password=required(f"{prefix}_PASSWORD"),
    )


def open_postgres_connection(
    settings: PostgresSettings,
    *,
    application_name: str | None = None,
    connect_timeout: int | None = None,
    statement_timeout_ms: int | None = None,
    lock_timeout_ms: int | None = None,
) -> object:
    """Open one UUID-enabled psycopg connection from canonical map settings.

    Args:
        settings: Validated shared host, port, database, user, and password values.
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
    settings_factory: Callable[[], _PostgresBackedSettings],
    repository_factory: Callable[[PostgresSettings], InitializableRepository],
) -> None:
    """Construct and initialize one service repository from its environment settings.

    Service entrypoints supply their direct settings and repository factories. This owner
    selects the nested shared PostgreSQL settings and delegates the established
    initialize/always-close lifecycle without coupling service-specific schemas or connection
    policy.

    Args:
        settings_factory: Zero-argument loader for validated service settings containing a
            ``postgres`` field.
        repository_factory: Constructor accepting the shared PostgreSQL settings.

    Returns:
        ``None`` after repository initialization and closure complete.

    Raises:
        Exception: Propagates settings, construction, or initialization failures. Constructed
            repositories are closed when initialization begins.
    """

    settings = settings_factory()
    initialize_repository(repository_factory(settings.postgres))


__all__ = [
    "PostgresSettings",
    "ReconnectablePostgresRepository",
    "initialize_repository",
    "initialize_repository_from_environment",
    "open_postgres_connection",
    "postgres_settings_from_environment",
]
