"""Exercise historical repair against the real Dagster PostgreSQL table schemas."""

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import psycopg2
import pytest
from dagster._core.storage.event_log.schema import SqlEventLogStorageMetadata
from dagster._core.storage.runs.schema import RunStorageSqlMetadata
from dagster._core.storage.schedules.schema import ScheduleStorageSqlMetadata
from psycopg2.extras import Json
from sqlalchemy import create_engine

from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket

SQL = Path("storage/recovery/map-dagster-history-reconcile.sql")


@pytest.fixture
def database(postgres_socket):
    """Build the deployed storage schemas inside an isolated native server."""
    connection = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    connection.autocommit = True
    with connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    engine = create_engine(
        "postgresql+psycopg2://testuser@/postgres", connect_args={"host": postgres_socket}
    )
    for metadata in (
        RunStorageSqlMetadata,
        SqlEventLogStorageMetadata,
        ScheduleStorageSqlMetadata,
    ):
        metadata.create_all(engine)
    engine.dispose()
    yield connection
    connection.close()


def bundle(connection):
    """Create a historical run whose event IDs collide with current writer IDs."""
    current, historical = str(uuid4()), str(uuid4())
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO runs(run_id,pipeline_name,status,run_body) "
            "VALUES (%s,'job','SUCCESS','new writer body') RETURNING id",
            (current,),
        )
        cursor.execute(
            "INSERT INTO run_tags(run_id,key,value) VALUES (%s,'policy','new')", (current,)
        )
        cursor.execute(
            "INSERT INTO event_logs(run_id,event,timestamp,dagster_event_type,asset_key) "
            "VALUES (%s,%s,'2026-01-01', 'ASSET_MATERIALIZATION','asset') RETURNING id",
            (current, json.dumps({"message": "current"})),
        )
        occupied = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO asset_keys(asset_key,last_materialization,"
            "last_materialization_timestamp,last_run_id,cached_status_data) "
            "VALUES ('asset',%s,'2026-02-01',%s,'cached')",
            (
                json.dumps({"storage_id": occupied, "event_log_entry": {"timestamp": 0}}),
                current,
            ),
        )
        cursor.execute(
            "SELECT current_database(),(pg_control_system()).system_identifier,"
            "(pg_control_checkpoint()).timeline_id"
        )
        name, system, timeline = cursor.fetchone()
    event = {
        "id": occupied,
        "run_id": historical,
        "event": json.dumps({"message": "historical"}),
        "dagster_event_type": "ASSET_MATERIALIZATION",
        "timestamp": "2026-01-02T00:00:00",
        "step_key": None,
        "asset_key": "asset",
        "partition": None,
    }
    child = {
        **event,
        "id": occupied + 1,
        "event": json.dumps(
            {"message": "child", "tags": {"dagster/input_event_pointer/asset": str(occupied)}}
        ),
        "timestamp": "2026-01-03T00:00:00",
    }
    data = {
        "target": {"database": name, "system": system, "timeline": timeline},
        "source": {"system": system, "recovery": True},
        "runs": [
            {
                "id": 100,
                "run_id": historical,
                "pipeline_name": "job",
                "status": "FAILURE",
                "run_body": "historical body",
            },
            {
                "id": 101,
                "run_id": current,
                "pipeline_name": "job",
                "status": "FAILURE",
                "run_body": "older writer body",
            },
        ],
        "run_tags": [
            {"id": 1, "run_id": current, "key": "policy", "value": "old"},
            {"id": 2, "run_id": historical, "key": "policy", "value": "historic"},
        ],
        "event_logs": [event, child, {**child, "id": occupied + 2}],
        "asset_event_tags": [
            {
                "id": 1,
                "event_id": occupied + 1,
                "asset_key": "asset",
                "key": "tag",
                "value": "historic",
                "event_timestamp": "2026-01-03T00:00:00",
            }
        ],
        "asset_keys": [
            {
                "id": 1,
                "asset_key": "asset",
                "last_materialization": json.dumps(
                    {
                        "storage_id": occupied + 1,
                        "event_log_entry": {
                            "timestamp": 100,
                            "tags": {"dagster/input_event_pointer/asset": str(occupied)},
                        },
                    }
                ),
                "last_materialization_timestamp": "2026-01-03T00:00:00",
                "last_run_id": historical,
            }
        ],
        "job_ticks": [
            {
                "id": 1,
                "job_origin_id": "origin",
                "selector_id": "selector",
                "status": "SUCCESS",
                "type": "SCHEDULE",
                "timestamp": "2026-01-03T00:00:00",
                "tick_body": "history",
            }
        ],
        "snapshots": [],
    }
    return data, current, historical, occupied


def apply(connection, data):
    """Use the same temporary input and SQL file as the operator command."""
    with connection.cursor() as cursor:
        cursor.execute("CREATE TEMP TABLE IF NOT EXISTS map_recovery_bundle(payload jsonb)")
        cursor.execute("TRUNCATE map_recovery_bundle")
        cursor.execute("INSERT INTO map_recovery_bundle VALUES (%s)", (Json(data),))
        try:
            cursor.execute(SQL.read_text())
        except psycopg2.Error:
            cursor.execute("ROLLBACK")
            raise


def test_recovery_preserves_writer_and_remaps_events_with_multiplicity(database):
    """Restore terminal history atomically and preserve current rows on repeated repair."""
    data, current, historical, occupied = bundle(database)
    data["run_tags"].append({"id": 3, "run_id": current, "key": "removed", "value": "old"})
    apply(database, data)
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM run_tags WHERE run_id=%s AND key='removed'", (current,)
        )
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT status,run_body FROM runs WHERE run_id=%s", (current,))
        assert cursor.fetchone() == ("SUCCESS", "new writer body")
        cursor.execute(
            "SELECT value FROM run_tags WHERE run_id=%s AND key='policy'", (current,)
        )
        assert cursor.fetchone()[0] == "new"
        cursor.execute(
            "SELECT id,event::jsonb FROM event_logs WHERE run_id=%s ORDER BY id", (historical,)
        )
        events = cursor.fetchall()
        assert len(events) == 3
        assert all(event_id != occupied for event_id, _ in events)
        assert events[1][1]["tags"]["dagster/input_event_pointer/asset"] == str(events[0][0])
        cursor.execute("SELECT event_id FROM asset_event_tags WHERE asset_key='asset'")
        assert cursor.fetchone()[0] == events[1][0]
        cursor.execute(
            "SELECT last_materialization::jsonb,last_run_id,"
            "last_materialization_timestamp,cached_status_data "
            "FROM asset_keys WHERE asset_key='asset'"
        )
        cached, last_run, stamp, status = cursor.fetchone()
        assert cached["storage_id"] == events[1][0]
        assert cached["event_log_entry"]["tags"]["dagster/input_event_pointer/asset"] == str(
            events[0][0]
        )
        assert last_run == current
        assert stamp == datetime(2026, 2, 1)
        assert status is None
        cursor.execute("SELECT count(*) FROM runs")
        assert cursor.fetchone()[0] == 2
        cursor.execute("SELECT count(*) FROM job_ticks")
        assert cursor.fetchone()[0] == 1
    apply(database, data)
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM event_logs")
        assert cursor.fetchone()[0] == 4
        cursor.execute("SELECT count(*) FROM job_ticks")
        assert cursor.fetchone()[0] == 1


@pytest.mark.parametrize(
    "failure",
    [
        "identity",
        "missing_identity",
        "nonterminal",
        "nonterminal_null",
        "missing_pointer",
        "missing_tag_event",
        "missing_tag_pointer",
        "missing_asset_event",
    ],
)
def test_invalid_history_rolls_back_without_changing_current_rows(database, failure):
    """Reject unsupported or incomplete input before it can leave a partial repair."""
    data, current, historical, _ = bundle(database)
    if failure == "identity":
        data["target"]["timeline"] += 1
    elif failure == "missing_identity":
        del data["source"]["recovery"]
    elif failure == "nonterminal_null":
        data["runs"][0]["status"] = None
    elif failure == "missing_tag_pointer":
        data["asset_event_tags"][0].update(
            key="dagster/input_event_pointer/asset", value="999999"
        )
    elif failure == "nonterminal":
        data["runs"][0]["status"] = "STARTED"
    elif failure == "missing_pointer":
        data["event_logs"][1]["event"] = json.dumps(
            {"tags": {"dagster/input_event_pointer/asset": "999999"}}
        )
    elif failure == "missing_tag_event":
        data["asset_event_tags"][0]["event_id"] = 999999
    elif failure == "missing_asset_event":
        data["asset_keys"][0]["last_materialization"] = json.dumps({"storage_id": 999999})
    with pytest.raises(psycopg2.Error):
        apply(database, data)
    database.rollback()
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM runs WHERE run_id=%s", (historical,))
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT run_body FROM runs WHERE run_id=%s", (current,))
        assert cursor.fetchone()[0] == "new writer body"
        cursor.execute("SELECT count(*) FROM event_logs")
        assert cursor.fetchone()[0] == 1


@pytest.mark.parametrize("failure", ["missing_table", "duplicate_tick", "snapshot_conflict"])
def test_invalid_bundle_structure_rolls_back(database, failure):
    """Reject ambiguous history and changes to immutable snapshots."""
    data, current, historical, _ = bundle(database)
    if failure == "missing_table":
        del data["asset_keys"]
    elif failure == "duplicate_tick":
        data["job_ticks"].append(dict(data["job_ticks"][0], id=2))
    else:
        with database.cursor() as cursor:
            cursor.execute(
                "INSERT INTO snapshots(snapshot_id,snapshot_body,snapshot_type) "
                "VALUES ('immutable',%s,'PIPELINE')",
                (b"current",),
            )
        data["snapshots"] = [
            {
                "id": 1,
                "snapshot_id": "immutable",
                "snapshot_body": "\\x6f6c64",
                "snapshot_type": "PIPELINE",
            }
        ]
    with pytest.raises(psycopg2.Error):
        apply(database, data)
    with database.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM runs WHERE run_id=%s", (historical,))
        assert cursor.fetchone()[0] == 0


def test_recovery_does_not_restore_asset_metadata_before_writer_wipe(database):
    """Keep cleared latest fields when the writer wiped older source history."""
    data, _, _, _ = bundle(database)
    with database.cursor() as cursor:
        cursor.execute(
            "UPDATE asset_keys SET wipe_timestamp='2026-02-01',last_materialization=NULL,"
            "last_run_id=NULL,last_materialization_timestamp=NULL,cached_status_data=NULL"
        )
    apply(database, data)
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT last_materialization,last_run_id,last_materialization_timestamp,"
            "wipe_timestamp FROM asset_keys"
        )
        assert cursor.fetchone() == (None, None, None, datetime(2026, 2, 1))


def test_recovery_reuses_existing_duplicate_events(database):
    """Reuse each existing event occurrence before inserting missing child history."""
    data, _, historical, _ = bundle(database)
    parent = data["event_logs"][0]
    data["event_logs"].append(dict(parent, id=4))
    with database.cursor() as cursor:
        cursor.execute(
            "INSERT INTO runs(run_id,pipeline_name,status,run_body) "
            "VALUES (%s,'job','FAILURE','existing terminal body')",
            (historical,),
        )
        existing = []
        for _ in range(2):
            cursor.execute(
                "INSERT INTO event_logs(run_id,event,dagster_event_type,timestamp,asset_key) "
                "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                (
                    historical,
                    parent["event"],
                    parent["dagster_event_type"],
                    parent["timestamp"],
                    parent["asset_key"],
                ),
            )
            existing.append(cursor.fetchone()[0])
    apply(database, data)
    apply(database, data)
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT id,event::jsonb FROM event_logs WHERE run_id=%s ORDER BY id", (historical,)
        )
        rows = cursor.fetchall()
        assert len(rows) == 4
        assert [row[0] for row in rows[:2]] == existing
        assert rows[2][1]["tags"]["dagster/input_event_pointer/asset"] == str(existing[0])
