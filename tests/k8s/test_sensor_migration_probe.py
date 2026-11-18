"""Verify runtime migration probes against committed rows in isolated PostgreSQL."""

from contextlib import closing
import json
from uuid import uuid4

import psycopg2
import pytest

from ingestion.sensors import migration_probe
from tests.support.postgres_runtime_test_support import postgres_socket  # noqa: F401


@pytest.fixture
def database(postgres_socket, monkeypatch):  # noqa: F811
    """Supply an isolated sensor event table and runtime connection settings."""
    for key, value in {
        "SENSOR_INGESTION_TOKEN": "test-probe-token",
        "SENSOR_INGESTION_POSTGRES_HOST": str(postgres_socket),
        "SENSOR_INGESTION_POSTGRES_PORT": "5432",
        "SENSOR_INGESTION_POSTGRES_DATABASE": "postgres",
        "SENSOR_INGESTION_POSTGRES_USER": "testuser",
        "SENSOR_INGESTION_POSTGRES_PASSWORD": "test-only",
    }.items():
        monkeypatch.setenv(key, value)
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as connection:
        with connection, connection.cursor() as cursor:
            cursor.execute(
                "create schema chirpstack; create table chirpstack.events "
                "(event_id uuid primary key, event_type text, payload jsonb, sources text[])"
            )
        yield connection
        with connection, connection.cursor() as cursor:
            cursor.execute("drop schema chirpstack cascade")


def test_first_install_probe_commits_row(database):
    """Require a visible committed row from a separate database connection."""
    identity = str(uuid4())
    assert migration_probe.probe("write", identity) == {"committed": identity}
    with database, database.cursor() as cursor:
        cursor.execute(
            "select event_type,payload from chirpstack.events where event_id=%s", (identity,)
        )
        event_type, payload = cursor.fetchone()
    assert event_type == "migration_probe"
    assert payload["deduplicationId"] == identity


@pytest.mark.parametrize("persist", [False, True])
def test_http_success_requires_committed_matching_event(database, monkeypatch, persist):
    """Reject an HTTP 204 that did not store the probe in the target database."""
    identity = str(uuid4())

    class Response:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def deliver(request, timeout):
        assert timeout == 15
        assert (
            request.full_url
            == "http://sensor:8080/chirpstack-integration?event=migration_probe"
        )
        payload = json.loads(request.data)
        if persist:
            with database, database.cursor() as cursor:
                cursor.execute(
                    "insert into chirpstack.events values (%s,%s,%s::jsonb,%s)",
                    (identity, "migration_probe", json.dumps(payload), ["chirpstack_http"]),
                )
        return Response()

    monkeypatch.setattr(migration_probe.urllib.request, "urlopen", deliver)
    if persist:
        assert migration_probe.probe("write", identity, "http://sensor:8080") == {
            "committed": identity
        }
    else:
        with pytest.raises(RuntimeError, match="not committed"):
            migration_probe.probe("write", identity, "http://sensor:8080")


def test_runtime_termination_stops_only_selected_session(database, postgres_socket):  # noqa: F811
    """Exercise the runtime entrypoint against a real migration backend."""
    from ingestion.sensors.migration_sessions import migration_session_name

    identity = str(uuid4())
    with closing(
        psycopg2.connect(
            host=postgres_socket,
            user="testuser",
            dbname="postgres",
            application_name=migration_session_name(identity),
        )
    ) as target:
        pid = target.get_backend_pid()
        assert migration_probe.probe("terminate", identity) == {"terminated": [pid]}
    with database.cursor() as cursor:
        cursor.execute("select 1")
        assert cursor.fetchone() == (1,)
