"""Qualify queue aggregates through native PostgreSQL without private-row access."""

import psycopg2
import pytest

from ingestion.dagster import runtime_database_role
from ingestion.dagster.dagster_upload_watcher_scaling import read_media_queue_counts
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


@pytest.fixture
def database(postgres_socket):
    """Keep real role checks and private data on an isolated native server."""
    connection = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    connection.autocommit = True
    with connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA IF EXISTS ihv_runtime_api CASCADE")
        cursor.execute("DROP SCHEMA IF EXISTS gis CASCADE")
        cursor.execute("DROP ROLE IF EXISTS ihv_dagster_runtime")
        cursor.execute("DROP ROLE IF EXISTS queue_owner")
        cursor.execute("DROP ROLE IF EXISTS queue_bystander")
        cursor.execute("DROP ROLE IF EXISTS ihv_media_queue_aggregate")
        cursor.execute("CREATE ROLE queue_owner NOLOGIN NOSUPERUSER")
        cursor.execute("CREATE ROLE ihv_dagster_runtime LOGIN NOSUPERUSER")
        cursor.execute("CREATE ROLE queue_bystander LOGIN NOSUPERUSER")
        cursor.execute("CREATE SCHEMA gis AUTHORIZATION queue_owner")
        cursor.execute("GRANT CREATE ON DATABASE postgres TO queue_owner")
        cursor.execute("GRANT USAGE, CREATE ON SCHEMA gis TO ihv_dagster_runtime")
        cursor.execute("SET ROLE queue_owner")
        cursor.execute(
            "CREATE TABLE gis.field_capture_media "
            "(media_id integer PRIMARY KEY,media_kind text,private_record text)"
        )
        cursor.execute(
            "CREATE TABLE gis.field_capture_media_jobs "
            "(media_id integer REFERENCES gis.field_capture_media,status text)"
        )
        cursor.execute(
            "INSERT INTO gis.field_capture_media VALUES "
            "(1,'photo','private photo'),(2,'audio','private audio'),"
            "(3,'video','private video'),(4,'video','private completed')"
        )
        cursor.execute(
            "INSERT INTO gis.field_capture_media_jobs VALUES "
            "(1,'queued'),(2,'running'),(3,'queued'),(4,'succeeded'),(4,'failed')"
        )
    try:
        yield connection
    finally:
        try:
            with connection.cursor() as cursor:
                cursor.execute("RESET ROLE")
                for role in (
                    "ihv_dagster_runtime",
                    "queue_owner",
                    "queue_bystander",
                    "ihv_media_queue_aggregate",
                ):
                    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,))
                    if cursor.fetchone():
                        cursor.execute(f"DROP OWNED BY {role} CASCADE")
        finally:
            connection.close()


def install(connection):
    """Use the same operator entry point as runtime role initialization."""
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
    try:
        runtime_database_role.configure_media_queue_access(connection)
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SET ROLE queue_owner")


def as_role(connection, role, query):
    """Run one statement as a real database role with no inherited owner rights."""
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
        cursor.execute(f"SET ROLE {role}")
        try:
            cursor.execute(query)
            return cursor.fetchall() if cursor.description else None
        finally:
            cursor.execute("RESET ROLE")
            cursor.execute("SET ROLE queue_owner")


def test_watcher_reads_only_pending_counts(database, postgres_socket, monkeypatch):
    """Photos need workers, audio and video need STT, and terminal jobs need neither."""
    install(database)
    install(database)
    for key, value in {
        "POSTGRES_HOST": postgres_socket,
        "POSTGRES_DB": "postgres",
        "POSTGRES_USER": "ihv_dagster_runtime",
        "POSTGRES_PASSWORD": "isolated-test",
    }.items():
        monkeypatch.setenv(key, value)
    counts = read_media_queue_counts()
    assert (counts.worker_jobs, counts.stt_jobs) == (3, 2)
    with database.cursor() as cursor:
        cursor.execute("DELETE FROM gis.field_capture_media_jobs")
    counts = read_media_queue_counts()
    assert (counts.worker_jobs, counts.stt_jobs) == (0, 0)


@pytest.mark.parametrize("table", ["field_capture_media", "field_capture_media_jobs"])
def test_runtime_cannot_read_private_rows(database, table):
    """The aggregate privilege must not grant access to either backing table."""
    install(database)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        as_role(database, "ihv_dagster_runtime", f"SELECT * FROM gis.{table}")


def test_unrelated_role_cannot_execute_aggregate(database):
    """Public execution must not expose even the aggregate to unrelated users."""
    install(database)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        as_role(
            database, "queue_bystander", "SELECT * FROM ihv_runtime_api.media_queue_counts()"
        )


def test_runtime_cannot_replace_trusted_aggregate(database):
    """A schema writable by the runtime must not own the trusted function."""
    install(database)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        as_role(database, "ihv_dagster_runtime", "CREATE TABLE ihv_runtime_api.shadow(id int)")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        as_role(
            database,
            "ihv_dagster_runtime",
            "CREATE OR REPLACE FUNCTION ihv_runtime_api.media_queue_counts() "
            "RETURNS TABLE(worker_jobs bigint,stt_jobs bigint) LANGUAGE sql AS 'SELECT 0,0'",
        )
    with database.cursor() as cursor:
        cursor.execute("GRANT CREATE ON SCHEMA public TO ihv_dagster_runtime")
    rows = as_role(
        database,
        "ihv_dagster_runtime",
        "CREATE TEMP TABLE field_capture_media_jobs(media_id int,status text);"
        "CREATE TABLE gis.shadow(id int);"
        "SET search_path=pg_temp,gis,public;"
        "SELECT * FROM ihv_runtime_api.media_queue_counts()",
    )
    assert rows == [(3, 2)]


def test_initializer_rejects_an_untrusted_existing_schema(database):
    """Do not adopt a privileged namespace created by the runtime role."""
    with database.cursor() as cursor:
        cursor.execute("RESET ROLE")
        cursor.execute("CREATE SCHEMA ihv_runtime_api AUTHORIZATION ihv_dagster_runtime")
        cursor.execute("SET ROLE queue_owner")
    with pytest.raises(psycopg2.Error):
        install(database)


def test_aggregate_owner_has_no_login_or_private_content_access(database, postgres_socket):
    """The definer reads only queue columns and cannot act as the runtime identity."""
    install(database)
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT rolcanlogin,rolsuper,rolcreaterole,rolbypassrls FROM pg_roles "
            "WHERE rolname='ihv_media_queue_aggregate'"
        )
        assert cursor.fetchone() == (False, False, False, False)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        as_role(
            database,
            "ihv_media_queue_aggregate",
            "SELECT private_record FROM gis.field_capture_media",
        )
    connection = psycopg2.connect(
        host=postgres_socket, user="ihv_dagster_runtime", dbname="postgres"
    )
    try:
        with connection.cursor() as cursor:
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cursor.execute("SET ROLE ihv_media_queue_aggregate")
    finally:
        connection.close()
