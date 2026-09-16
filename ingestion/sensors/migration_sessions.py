"""Identify one migration Pod's database sessions and verify their termination."""

from __future__ import annotations

from typing import Any
from uuid import UUID


def migration_session_name(pod_uid: str) -> str:
    """Return a bounded PostgreSQL application name for a canonical Kubernetes Pod UID.

    Raises:
        ValueError: The supplied identity is not a nonzero UUID.
    """

    identity = UUID(pod_uid)
    if not identity.int:
        raise ValueError("Migration Pod UID must not be zero")
    return f"ihv-sensor-migration/{identity}"


def terminate_migration_sessions(connection: Any, pod_uid: str) -> tuple[int, ...]:
    """Stop only the selected Pod's sessions in the connected database and verify removal.

    The caller must first stop the owned Job to prevent new connections. The caller owns
    the control connection and must have permission to terminate the migration sessions.
    This function never targets its own backend or sessions in another database.

    Args:
        connection: Dedicated control connection to the migration's database.
        pod_uid: Verified UID of the migration Pod whose Job has been stopped.

    Returns:
        Backend process IDs whose termination was confirmed by PostgreSQL.

    Raises:
        ValueError: The Pod UID is invalid.
        RuntimeError: Termination failed or a matching session remains.
        psycopg2.Error: A bounded control query fails.
    """

    name = migration_session_name(pod_uid)
    with connection, connection.cursor() as cursor:
        cursor.execute("set local statement_timeout = '15s'")
        cursor.execute(
            "select pid, pg_terminate_backend(pid, 5000) from pg_stat_activity "
            "where datname = current_database() and application_name = %s "
            "and backend_type = 'client backend' and pid <> pg_backend_pid()",
            (name,),
        )
        results = cursor.fetchall()
        if any(not stopped for _pid, stopped in results):
            raise RuntimeError("Migration session termination was not confirmed")
        cursor.execute("select pg_stat_clear_snapshot()")
        cursor.execute(
            "select count(*) from pg_stat_activity "
            "where datname = current_database() and application_name = %s",
            (name,),
        )
        if cursor.fetchone() != (0,):
            raise RuntimeError("Migration sessions remain after termination")
    return tuple(pid for pid, _stopped in results)
