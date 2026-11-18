"""Qualify an insert-only raw archive repair against the actual sensor schema."""

from pathlib import Path
from uuid import uuid4

import psycopg2
from psycopg2.extras import Json
import pytest

from ingestion.sensors.schema import initialize_sensor_schema
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket

SQL = Path("storage/recovery/map-sensor-history-reconcile.sql")


@pytest.fixture
def database(postgres_socket):
    """Create native tables with their real uniqueness and reference constraints."""
    connection = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    with connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA IF EXISTS chirpstack CASCADE")
        initialize_sensor_schema(cursor)
    connection.commit()
    connection.autocommit = True
    yield connection
    connection.close()


def bundle(connection):
    """Keep raw values, provenance, quality flags and original receipt times."""
    event_id = str(uuid4())
    event = dict(
        event_id=event_id,
        event_type="up",
        observed_at="2026-11-12T00:00:00Z",
        observed_at_ns=1794441600000000000,
        dev_eui="0123456789abcdef",
        device_name="retained",
        application_name="soil",
        payload={"object": {"temperature": None}, "quality": ["missing"]},
        sources=["chirpstack-http"],
        received_at="2026-11-12T00:00:01Z",
        updated_at="2026-11-12T00:00:02Z",
    )
    uplink = dict(
        deduplication_id=event_id,
        observed_at=event["observed_at"],
        observed_at_ns=event["observed_at_ns"],
        dev_eui=event["dev_eui"],
        application_name="soil",
        device_name="retained",
        tags={"source": "raw"},
        object={"temperature": None},
        rx_info=[],
        tx_info={},
        sources=event["sources"],
        received_at=event["received_at"],
        updated_at=event["updated_at"],
        data="\\x00ff",
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_database(),(pg_control_system()).system_identifier,"
            "(pg_control_checkpoint()).timeline_id"
        )
        name, system, timeline = cursor.fetchone()
    return dict(
        target=dict(database=name, system=system, timeline=timeline),
        source=dict(system=system, recovery=True),
        events=[event],
        uplinks=[uplink],
    )


def apply(connection, data):
    """Supply the same temporary JSON input as the incident command."""
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE TEMP TABLE IF NOT EXISTS map_sensor_recovery_bundle(payload jsonb)"
        )
        cursor.execute("TRUNCATE map_sensor_recovery_bundle")
        cursor.execute("INSERT INTO map_sensor_recovery_bundle VALUES (%s)", (Json(data),))
        try:
            cursor.execute(SQL.read_text())
        except psycopg2.Error:
            cursor.execute("ROLLBACK")
            raise


def test_archive_insert_preserves_raw_values_and_is_idempotent(database):
    """Restore each row once, with exact raw JSON, bytea and source timestamps."""
    data = bundle(database)
    apply(database, data)
    apply(database, data)
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM chirpstack.events")
        assert cursor.fetchone()[0] == 1
        cursor.execute(
            "SELECT object,tags,data,sources,extract(epoch FROM updated_at) "
            "FROM chirpstack.uplinks"
        )
        obj, tags, raw, sources, stamp = cursor.fetchone()
        assert obj == {"temperature": None}
        assert tags == {"source": "raw"}
        assert bytes(raw) == b"\x00\xff"
        assert sources == ["chirpstack-http"]
        assert int(stamp) == 1794441602


@pytest.mark.parametrize(
    "failure",
    ["identity", "missing_table", "duplicate", "conflict", "natural_key", "missing_parent"],
)
def test_archive_rejection_is_atomic(database, failure):
    """Reject conflicting or incomplete input without a partial archive write."""
    data = bundle(database)
    if failure == "identity":
        data["target"]["timeline"] += 1
    elif failure == "missing_table":
        del data["uplinks"]
    elif failure == "duplicate":
        data["events"].append(dict(data["events"][0]))
    elif failure == "conflict":
        apply(database, data)
        data["events"][0]["payload"] = {"quality": ["conflicting"]}
    elif failure == "natural_key":
        apply(database, data)
        data["events"][0]["event_id"] = str(uuid4())
        data["uplinks"][0]["deduplication_id"] = data["events"][0]["event_id"]
    else:
        data["uplinks"][0]["deduplication_id"] = str(uuid4())
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM chirpstack.events")
        before = cursor.fetchone()[0]
    with pytest.raises(psycopg2.Error):
        apply(database, data)
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM chirpstack.events")
        assert cursor.fetchone()[0] == before
        if failure == "conflict":
            cursor.execute("SELECT payload FROM chirpstack.events")
            assert cursor.fetchone()[0] == bundle_payload()


def bundle_payload():
    """Return the unchanged raw payload used by the conflicting input case."""
    return {"object": {"temperature": None}, "quality": ["missing"]}
