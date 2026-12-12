"""Historical forward repair preserves live rows and checkpoints through real PostgreSQL."""

from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import psycopg2
import pytest
from influxdb_client.client.flux_table import FluxRecord

from sensors.influxdb.runtime import bridge_mapping, bridge_store, historical_forward
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


START = datetime(2026, 10, 12, 8, tzinfo=timezone.utc)
TARGET = bridge_store.BucketTarget("fixture-org", "ihv")


def record(second, value=12, **tags):
    return SimpleNamespace(
        values={"device_name": "sensor-a", "_value": value, **tags},
        get_time=lambda: START + timedelta(seconds=second),
        get_measurement=lambda: "weather",
        get_field=lambda: "temperature",
        get_value=lambda: value,
    )


class InfluxFixture:
    """Stand in for the remote encoded Flux response, without replacing the mapper."""

    def __init__(self, records):
        self.records = []
        for item in records:
            value = FluxRecord(0)
            value.values = {
                **item.values,
                "_time": item.get_time(),
                "_measurement": item.get_measurement(),
                "_field": item.get_field(),
            }
            self.records.append(value)

    def query_api(self):
        return self

    def query_stream(self, query, *, org):
        assert org == TARGET.organization
        assert "json.encode(v:r._value)" in query
        return iter(self.records)


@pytest.fixture
def database(postgres_socket, monkeypatch):
    for name, value in {
        "PG_HOST": postgres_socket,
        "PG_DB": "postgres",
        "PG_USER": "testuser",
        "PG_PASS": "",
        "PG_SSLMODE": "disable",
    }.items():
        monkeypatch.setattr(bridge_store, name, value)
    with bridge_store.timescale_connection() as c, c.cursor() as q:
        q.execute("DROP SCHEMA IF EXISTS telemetry CASCADE")
    bridge_store.ensure_schema()
    bridge_store.set_watermark(TARGET, START + timedelta(days=30))
    bridge_store.start_repair(TARGET, START)
    with bridge_store.timescale_connection() as c:
        yield c


def plan(database, records):
    encoded = [
        record(
            r.get_time().second,
            json.dumps(r.get_value()),
            **{k: v for k, v in r.values.items() if k not in ["device_name", "_value"]},
        )
        for r in records
    ]
    return historical_forward.create_plan(
        InfluxFixture(encoded), database, TARGET, START, START + timedelta(minutes=1)
    )


def seed(database, records, target=TARGET):
    with database.cursor() as q:
        bridge_store.flush(q, [bridge_mapping.record_to_row(r, target) for r in records])
    database.commit()


def rows(database):
    with database.cursor() as q:
        q.execute(
            "SELECT time, device_id, measurement_name, value, value_text, tags, bucket, "
            "organization FROM telemetry.bridge_points ORDER BY organization,bucket,time"
        )
        return q.fetchall()


def checkpoints(database):
    with database.cursor() as q:
        q.execute("SELECT * FROM telemetry.bridge_targets ORDER BY organization,bucket")
        a = q.fetchall()
        q.execute(
            "SELECT * FROM telemetry.bridge_target_repairs ORDER BY organization,bucket,hour"
        )
        return a, q.fetchall()


def test_plan_is_read_only_and_apply_is_additive_idempotent_and_scoped(database):
    """Plan without writes, then add only missing target rows once and keep checkpoints."""
    seed(database, [record(0)])
    seed(database, [record(1, 999)], bridge_store.BucketTarget("other-org", TARGET.bucket))
    before = rows(database)
    progress = checkpoints(database)
    frozen = plan(database, [record(0), record(1, 13), record(2, "A\r\nB\tC")])
    assert rows(database) == before
    assert frozen["counts"] == {"source": 3, "present": 1, "missing": 2}
    digest = historical_forward.plan_digest(frozen)
    result = historical_forward.apply_plan(
        database, frozen, expected_sha256=digest, batch_size=1
    )
    assert result["inserted"] == 2 and result["remaining_missing"] == 0
    assert len(rows(database)) == 4
    assert rows(database)[0:1] == before[0:1]
    assert any(row[4] == "A\r\nB\tC" for row in rows(database))
    assert checkpoints(database) == progress
    again = historical_forward.apply_plan(
        database, frozen, expected_sha256=digest, batch_size=1
    )
    assert again["inserted"] == 0 and again["remaining_missing"] == 0
    assert checkpoints(database) == progress


def test_plan_rejects_existing_value_conflicts_without_writing(database):
    """Refuse a plan whose source value differs from a stored row and write nothing."""
    seed(database, [record(0, 100)])
    before = rows(database)
    with pytest.raises(ValueError, match="conflict"):
        plan(database, [record(0, 12), record(1, 13)])
    assert rows(database) == before


def test_mapping_collisions_fail_even_if_values_are_identical(database):
    """Refuse a plan where two source records map to one row, even with equal values."""
    with pytest.raises(ValueError, match="collision"):
        plan(database, [record(0, 12, site="a"), record(0, 12, site="b")])
    assert rows(database) == []


def test_changed_plan_is_rejected_before_any_write(database):
    """Refuse a plan whose content no longer matches its expected hash, before writes."""
    frozen = plan(database, [record(0)])
    digest = historical_forward.plan_digest(frozen)
    frozen["rows"][0][3] = 999
    with pytest.raises(ValueError, match="hash"):
        historical_forward.apply_plan(database, frozen, expected_sha256=digest)
    assert rows(database) == []


def test_partial_batch_failure_can_resume_without_rewriting_committed_rows(database):
    """Resume after a failed batch and insert only the rows not yet committed."""
    frozen = plan(database, [record(0), record(1), record(2)])
    digest = historical_forward.plan_digest(frozen)
    progress = checkpoints(database)
    with database.cursor() as q:
        q.execute(
            "CREATE FUNCTION telemetry.reject_fixture() RETURNS trigger "
            "LANGUAGE plpgsql AS $$ "
            "BEGIN IF NEW.time='2026-10-12 08:00:02+00' THEN "
            "RAISE EXCEPTION 'fixture interruption'; END IF; RETURN NEW; END $$"
        )
        q.execute(
            "CREATE TRIGGER fixture_failure BEFORE INSERT ON telemetry.bridge_points "
            "FOR EACH ROW EXECUTE FUNCTION telemetry.reject_fixture()"
        )
    database.commit()
    with pytest.raises(psycopg2.Error, match="fixture interruption"):
        historical_forward.apply_plan(database, frozen, expected_sha256=digest, batch_size=2)
    assert len(rows(database)) == 2
    with database.cursor() as q:
        q.execute("DROP TRIGGER fixture_failure ON telemetry.bridge_points")
    database.commit()
    result = historical_forward.apply_plan(
        database, frozen, expected_sha256=digest, batch_size=2
    )
    assert result["inserted"] == 1 and result["remaining_missing"] == 0
    assert len(rows(database)) == 3 and checkpoints(database) == progress


def test_concurrent_conflicting_writer_is_preserved_and_candidate_batch_rolls_back(
    database, monkeypatch
):
    """Keep a concurrent writer's different value and roll back the whole batch."""
    frozen = plan(database, [record(0), record(1)])
    flush = bridge_store.flush

    def concurrent_insert(cursor, pending):
        with bridge_store.timescale_connection() as peer, peer.cursor() as q:
            flush(q, [bridge_mapping.record_to_row(record(0, 777), TARGET)])
        return flush(cursor, pending)

    monkeypatch.setattr(bridge_store, "flush", concurrent_insert)
    with pytest.raises(ValueError, match="conflict"):
        historical_forward.apply_plan(
            database, frozen, expected_sha256=historical_forward.plan_digest(frozen)
        )
    actual = rows(database)
    assert len(actual) == 1 and actual[0][3] == 777


def test_concurrent_matching_writer_is_accepted_without_double_count(database, monkeypatch):
    """Accept a matching row from a concurrent writer and do not count it as inserted."""
    frozen = plan(database, [record(0), record(1)])
    flush = bridge_store.flush

    def concurrent_insert(cursor, pending):
        with bridge_store.timescale_connection() as peer, peer.cursor() as q:
            flush(q, [bridge_mapping.record_to_row(record(0), TARGET)])
        return flush(cursor, pending)

    monkeypatch.setattr(bridge_store, "flush", concurrent_insert)
    result = historical_forward.apply_plan(
        database, frozen, expected_sha256=historical_forward.plan_digest(frozen)
    )
    assert result["remaining_missing"] == 0 and len(rows(database)) == 2
    assert result["inserted"] == 1


def test_disappeared_baseline_row_aborts_without_expanding_the_insert_scope(database):
    """Abort when a planned existing row disappears and do not insert it as missing."""
    seed(database, [record(0)])
    frozen = plan(database, [record(0), record(1)])
    with database.cursor() as q:
        q.execute("DELETE FROM telemetry.bridge_points")
    database.commit()
    with pytest.raises(ValueError, match="preserved existing identity disappeared"):
        historical_forward.apply_plan(
            database, frozen, expected_sha256=historical_forward.plan_digest(frozen)
        )
    assert rows(database) == []


def test_wrong_database_binding_refuses_even_a_rehashed_plan(database):
    """Refuse a plan bound to another database even when its hash was recomputed."""
    frozen = plan(database, [record(0)])
    frozen["database"]["database"] = "unqualified-target"
    with pytest.raises(ValueError, match="database binding"):
        historical_forward.apply_plan(
            database, frozen, expected_sha256=historical_forward.plan_digest(frozen)
        )
    assert rows(database) == []


@pytest.mark.parametrize("value", [True, False, 0, 12.5, "A\rB\nC\tD", "001"])
def test_encoded_source_keeps_the_existing_bridge_scalar_contract(database, value):
    """Store encoded source scalars with the same value columns as the live bridge."""
    frozen = plan(database, [record(0, value)])
    expected = bridge_mapping.record_to_row(record(0, value), TARGET)
    assert frozen["rows"][0][3:6] == [expected[3], expected[4], expected[5].adapted]
    historical_forward.apply_plan(
        database, frozen, expected_sha256=historical_forward.plan_digest(frozen)
    )
    assert rows(database)[0][3:6] == (expected[3], expected[4], expected[5].adapted)


def test_empty_or_unknown_source_cannot_qualify_a_plan(database):
    """Refuse a plan from an empty source or a record with no known device identity."""
    with pytest.raises(ValueError, match="Empty source"):
        plan(database, [])
    source = record(0)
    source.values["device_name"] = "unknown"
    item = FluxRecord(0)
    item.values = {
        "device_name": "unknown",
        "_value": "12",
        "_time": START,
        "_measurement": "weather",
        "_field": "temperature",
    }
    client = InfluxFixture([])
    client.records = [item]
    with pytest.raises(ValueError, match="device identity"):
        historical_forward.create_plan(
            client, database, TARGET, START, START + timedelta(minutes=1)
        )
