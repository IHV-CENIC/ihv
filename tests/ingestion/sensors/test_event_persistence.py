"""Characterize sensor event rows through an isolated PostgreSQL server."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
from uuid import UUID

import psycopg2
from psycopg2.extras import register_uuid
import pytest

from ingestion.sensors.contracts import uplink_from_http_event
from ingestion.sensors.repository import SensorRepository
from ingestion.sensors.schema import initialize_sensor_schema
from tests.support import postgres_runtime_test_support as postgres_support
from tests.support.sensor_ingestion_support import uplink_payload


@pytest.fixture
def database_socket(monkeypatch):
    """Keep the private server and its Unix socket under the project scratch root.

    A fresh checkout has no ``tmp/``, because Git tracks no file there, so we make it.
    """
    scratch = Path.cwd() / "tmp"
    scratch.mkdir(exist_ok=True)

    def directory(*args, **kwargs):
        """Place fixture files under the project scratch directory."""
        kwargs["dir"] = scratch
        return tempfile.TemporaryDirectory(*args, **kwargs)

    monkeypatch.setattr(
        postgres_support, "tempfile", SimpleNamespace(TemporaryDirectory=directory)
    )
    yield from postgres_support.postgres_socket.__wrapped__()


@pytest.mark.parametrize("historical_first", [False, True])
def test_event_writers_preserve_live_payload_and_exact_time(database_socket, historical_first):
    """Keep live payloads authoritative in both source orders for raw and bulk writes."""
    with closing(
        psycopg2.connect(host=database_socket, user="testuser", dbname="postgres")
    ) as connection:
        register_uuid(conn_or_curs=connection)
        with connection, connection.cursor() as cursor:
            initialize_sensor_schema(cursor)
        repository = SensorRepository(connection)
        payload = uplink_payload()
        payload["time"] = "2026-08-20T06:01:02.123456789Z"
        live = uplink_from_http_event(payload)
        historical = replace(live, raw_event=None, sources=("influxdb",))
        ordered = [historical, live] if historical_first else [live, historical]
        for uplink in ordered:
            repository.write_uplink(uplink)
        ack = {**payload, "deduplicationId": "0c7defe7-6754-4f23-a0c1-a4ac242ddf9d"}
        history_ack = {**ack, "object": {"historical": True}}
        raw_order = [(history_ack, "influxdb"), (ack, "chirpstack_http")]
        if not historical_first:
            raw_order.reverse()
        for raw, source in raw_order:
            assert repository.write_raw_event("ack", raw, source=source) == UUID(
                ack["deduplicationId"]
            )
        with connection, connection.cursor() as cursor:
            cursor.execute(
                "select observed_at_ns, payload, sources from chirpstack.events "
                "where event_id=%s",
                (live.deduplication_id,),
            )
            assert cursor.fetchone() == (
                1_787_205_662_123_456_789,
                payload,
                ["chirpstack_http", "influxdb"],
            )
            cursor.execute(
                "select observed_at_ns, payload, sources from chirpstack.events "
                "where event_id=%s",
                (UUID(ack["deduplicationId"]),),
            )
            assert cursor.fetchone() == (
                1_787_205_662_123_456_789,
                ack,
                ["chirpstack_http", "influxdb"],
            )
            cursor.execute("select count(*) from chirpstack.uplinks")
            assert cursor.fetchone() == (1,)
