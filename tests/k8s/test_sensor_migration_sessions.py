"""Exercise migration cancellation against isolated PostgreSQL sessions and real locks."""

from contextlib import ExitStack, closing
from uuid import uuid4

import psycopg2
import pytest

from ingestion.sensors.migration_sessions import (
    migration_session_name,
    terminate_migration_sessions,
)
from tests.support.postgres_runtime_test_support import postgres_socket  # noqa: F401


def test_termination_releases_locks_without_stopping_other_runs(postgres_socket):  # noqa: F811
    """Terminate the selected run, release its locks, and preserve other runs and databases."""
    uid = str(uuid4())
    with ExitStack() as stack:

        def connect(database="postgres", application_name="migration-controller"):
            return stack.enter_context(
                closing(
                    psycopg2.connect(
                        host=postgres_socket,
                        user="testuser",
                        dbname=database,
                        application_name=application_name,
                    )
                )
            )

        control = connect()
        target = connect(application_name=migration_session_name(uid))
        other = connect(application_name=migration_session_name(str(uuid4())))
        other_database = connect("template1", migration_session_name(uid))
        target_pid = target.get_backend_pid()
        with control, control.cursor() as cursor:
            cursor.execute("create table migration_abort_probe (value integer)")
        try:
            with target.cursor() as cursor:
                cursor.execute("lock table migration_abort_probe in access exclusive mode")
                cursor.execute("select pg_advisory_lock(734091)")
            with pytest.raises(psycopg2.errors.LockNotAvailable):
                with control, control.cursor() as cursor:
                    cursor.execute("set local lock_timeout = '100ms'")
                    cursor.execute("insert into migration_abort_probe values (1)")
            assert terminate_migration_sessions(control, uid) == (target_pid,)
            assert terminate_migration_sessions(control, uid) == ()
            with control, control.cursor() as cursor:
                cursor.execute("set local lock_timeout = '100ms'")
                cursor.execute("insert into migration_abort_probe values (2)")
                cursor.execute("select pg_try_advisory_lock(734091)")
                assert cursor.fetchone() == (True,)
                cursor.execute("select pg_advisory_unlock(734091)")
            for connection in (other, other_database):
                with connection.cursor() as cursor:
                    cursor.execute("select 1")
                    assert cursor.fetchone() == (1,)
        finally:
            target.close()
            with control, control.cursor() as cursor:
                cursor.execute("drop table migration_abort_probe")


def test_control_session_is_not_killed_or_reported_as_cleared(postgres_socket):  # noqa: F811
    """Reject a remaining self session without terminating the controller connection."""
    uid = str(uuid4())
    with closing(
        psycopg2.connect(
            host=postgres_socket,
            user="testuser",
            dbname="postgres",
            application_name=migration_session_name(uid),
        )
    ) as connection:
        with pytest.raises(RuntimeError, match="remain"):
            terminate_migration_sessions(connection, uid)
        with connection.cursor() as cursor:
            cursor.execute("select 1")
            assert cursor.fetchone() == (1,)


@pytest.mark.parametrize("uid", ["", "not-a-uid", "00000000-0000-0000-0000-000000000000"])
def test_invalid_identity_fails_before_database_access(uid):
    """Reject missing, malformed, and nil run identities before any database action."""
    with pytest.raises(ValueError):
        terminate_migration_sessions(object(), uid)


def test_session_name_fits_without_truncating_the_pod_identity():
    """Preserve the entire canonical Pod UID inside PostgreSQL's application-name limit."""
    uid = str(uuid4())
    name = migration_session_name(uid)
    assert name.endswith(uid)
    assert len(name.encode()) < 64
