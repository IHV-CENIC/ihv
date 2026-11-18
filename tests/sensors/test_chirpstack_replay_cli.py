"""Run the one-shot replay command against isolated PostgreSQL storage."""

from contextlib import closing
import json
import os
import subprocess
import sys
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import make_dsn
import pytest

from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


@pytest.mark.parametrize("enabled", [False, True])
def test_replay_cli_emits_nested_counts_with_real_postgres(postgres_socket, enabled):
    """Initialize storage and report empty batches without contacting external sinks."""

    database = "replay_" + uuid4().hex
    admin = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    admin.autocommit = True
    try:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    finally:
        admin.close()
    dsn = make_dsn(host=postgres_socket, user="testuser", dbname=database)
    with (
        closing(psycopg2.connect(dsn)) as connection,
        connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            "CREATE TABLE public.device (dev_eui bytea, application_id uuid, variables jsonb)"
        )
        cursor.execute(
            "CREATE TABLE public.application_integration "
            "(application_id uuid, kind text, configuration jsonb)"
        )
        cursor.execute(
            "CREATE TABLE public.event_up ("
            "deduplication_id uuid PRIMARY KEY, time timestamptz, "
            "tenant_id uuid, tenant_name text, application_id uuid, application_name text, "
            "device_profile_id uuid, device_profile_name text, device_name text, "
            "dev_eui text, tags jsonb, dev_addr text, adr boolean, dr integer, "
            "f_cnt integer, f_port integer, confirmed boolean, data bytea, "
            "object jsonb, rx_info jsonb, tx_info jsonb)"
        )

    completed = subprocess.run(
        [sys.executable, "-m", "sensors.chirpstack.local_archive.replay", "--once"],
        env={
            **os.environ,
            "ARCHIVE_POSTGRES_DSN": dsn,
            "CHIRPSTACK_CORE_POSTGRES_DSN": dsn,
            "ARCHIVE_REPLAY_ENABLED": str(enabled).lower(),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["enabled"] is enabled
    assert result["configuration_snapshots_refreshed"] == 0
    assert result["batch"] == {"claimed": 0, "delivered": 0, "failed": 0, "blocked": 0}
    assert result["ledger"]["delivered"] == 0
    assert result["ledger"]["blocked"] == 0
    assert set(result) == {"enabled", "configuration_snapshots_refreshed", "batch", "ledger"}
    assert not completed.stderr
