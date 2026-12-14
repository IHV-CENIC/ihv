"""Claim untried replay rows before retried rows in a real PostgreSQL ledger."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import make_dsn

from sensors.chirpstack.local_archive.delivery_repository import ArchiveDeliveryRepository
from sensors.chirpstack.local_archive.schema import SCHEMA, initialize_archive_database
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


def _archive_with_events(socket: str, count: int) -> tuple[str, list[str]]:
    """Create an archive database whose trigger enqueues one row per sink for each event."""
    database = "claim_" + uuid4().hex
    admin = psycopg2.connect(host=socket, user="testuser", dbname="postgres")
    admin.autocommit = True
    try:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    finally:
        admin.close()
    dsn = make_dsn(host=socket, user="testuser", dbname=database)
    with (
        closing(psycopg2.connect(dsn)) as connection,
        connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            "CREATE TABLE public.event_up ("
            "deduplication_id uuid PRIMARY KEY, time timestamptz, "
            "tenant_id uuid, tenant_name text, application_id uuid, application_name text, "
            "device_profile_id uuid, device_profile_name text, device_name text, "
            "dev_eui text, tags jsonb, dev_addr text, adr boolean, dr integer, "
            "f_cnt integer, f_port integer, confirmed boolean, data bytea, "
            "object jsonb, rx_info jsonb, tx_info jsonb)"
        )
    initialize_archive_database(dsn)
    start = datetime(2026, 12, 12, 9, tzinfo=timezone.utc)
    ids = [str(uuid4()) for _ in range(count)]
    with (
        closing(psycopg2.connect(dsn)) as connection,
        connection,
        connection.cursor() as cursor,
    ):
        for minute, ident in enumerate(ids):
            cursor.execute(
                "INSERT INTO public.event_up (deduplication_id, time, tenant_name, "
                "application_name, device_profile_name, device_name, dev_eui, tags, dev_addr, "
                "adr, dr, f_cnt, f_port, confirmed, data, object, rx_info, tx_info) VALUES "
                "(%s, %s, 'tenant', 'app', 'profile', 'device', '0011', '{}', '01', true, 3, "
                "%s, 2, false, '\\x00', '{}', '[]', '{}')",
                (ident, start + timedelta(minutes=minute), minute),
            )
    return dsn, ids


def _fail_earlier(dsn: str, ids: list[str], sink: str) -> None:
    """Leave earlier rows due again after failed attempts, as on December 12."""
    with (
        closing(psycopg2.connect(dsn)) as connection,
        connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            f"UPDATE {SCHEMA}.deliveries SET attempt_count = 5, "
            "next_attempt_at = now() - interval '1 minute', last_error = 'HTTP 500' "
            "WHERE sink = %s AND deduplication_id = ANY(%s::uuid[])",
            (sink, ids),
        )


def test_untried_rows_go_before_retried_rows_of_the_same_sink(postgres_socket):
    """Give later untried rows the claim, so failing old rows cannot block a sink."""
    dsn, ids = _archive_with_events(postgres_socket, 5)
    _fail_earlier(dsn, ids[:3], "thingsboard")
    repository = ArchiveDeliveryRepository(dsn)

    first = repository.claim_deliveries(2, 60, sinks=("thingsboard",))
    second = repository.claim_deliveries(2, 60, sinks=("thingsboard",))

    assert [str(item.deduplication_id) for item in first] == ids[3:5]
    assert [item.attempt_count for item in first] == [1, 1]
    assert [str(item.deduplication_id) for item in second] == ids[0:2]
    assert [item.attempt_count for item in second] == [6, 6]


def test_retried_rows_fill_a_claim_that_untried_rows_leave_open(postgres_socket):
    """Retry failed rows in event order once every untried row of the sink has a lease."""
    dsn, ids = _archive_with_events(postgres_socket, 4)
    _fail_earlier(dsn, ids[:2], "thingsboard")
    repository = ArchiveDeliveryRepository(dsn)

    claimed = repository.claim_deliveries(3, 60, sinks=("thingsboard",))
    influx = repository.claim_deliveries(4, 60, sinks=("influxdb",))

    assert [str(item.deduplication_id) for item in claimed] == [ids[2], ids[3], ids[0]]
    assert [str(item.deduplication_id) for item in influx] == ids
