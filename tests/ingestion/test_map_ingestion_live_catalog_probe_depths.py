"""Load probe depth changes into the live catalog against an isolated PostgreSQL 18 server.

The depth table uses no PostGIS types, so a plain PostgreSQL server runs its real DDL.
"""

from contextlib import closing
import itertools
import json

import psycopg2
import psycopg2.errors
import pytest

from ingestion.catalog.live_catalog_probe_depths import sync_probe_depths
from ingestion.catalog.live_catalog_schema_plan import build_live_catalog_schema_plan
from ingestion.commands import cli_reference_commands
from ingestion.commands.cli import main as ingestion_main
from sensors.influxdb.probe_depths import ProbeDepths, load_probe_depths, parse_probe_depths
from tests.support.postgres_runtime_test_support import postgres_bin_dir, postgres_socket  # noqa: F401

QUAD = "a84041d7245dcd90"
SINGLE = "a8404169155dcab2"
SOURCE = "sensors/data/probe_depths.json"
MOVED = "2027-03-01T17:30:00Z"
_SCHEMAS = itertools.count()
Probe = tuple[str, int, list[tuple[str | None, float]]]


def depth_record(*probes: Probe) -> dict:
    """Build a depth file document from (DevEUI, channel, changes) tuples."""
    return {
        "unit": "cm",
        "probes": [
            {
                "dev_eui": dev_eui,
                "probe_channel": channel,
                "changes": [{"effective_from": when, "depth_cm": cm} for when, cm in changes],
            }
            for dev_eui, channel, changes in probes
        ],
    }


def depths(*probes: Probe) -> ProbeDepths:
    """Parse a depth record built from (DevEUI, channel, changes) tuples."""
    return parse_probe_depths(depth_record(*probes))


ORIGINAL: tuple[Probe, ...] = (
    (QUAD, 2, [(None, 45.72), (MOVED, 30.48)]),
    (SINGLE, 0, [(None, 45.72)]),
)


@pytest.fixture
def catalog(postgres_socket):  # noqa: F811
    """Create the depth and audit tables from the schema plan in a new schema."""
    schema = f"catalog_{next(_SCHEMAS)}"
    tables = [
        statement
        for statement in build_live_catalog_schema_plan(schema).object_statements
        if f"{schema}.map_catalog_probe_depths (" in statement
        or f"{schema}.map_catalog_audit (" in statement
    ]
    assert len(tables) == 2
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as connection:
        with connection, connection.cursor() as cursor:
            cursor.execute(f"create schema {schema}")
            for statement in tables:
                cursor.execute(statement)
        yield connection, schema


def audit_rows(connection, schema: str) -> list[tuple]:
    """Return (record_id, action, previous_state, new_state) in write order."""
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select record_id, action, previous_state, new_state "
            f"from {schema}.map_catalog_audit order by audit_id"
        )
        return cursor.fetchall()


def test_a_first_load_inserts_each_change_and_sql_answers_both_sides(catalog) -> None:
    """Each change gets one row and one audit row, and the start of history is -infinity."""
    connection, schema = catalog
    result = sync_probe_depths(connection, schema, depths(*ORIGINAL), source_uri=SOURCE)
    assert result == {"inserted": 3, "updated": 0, "unchanged": 0, "catalog_only": []}
    audit = audit_rows(connection, schema)
    assert [row[:3] for row in audit] == [
        (f"{SINGLE}/0/start", "probe_depth_inserted", None),
        (f"{QUAD}/2/start", "probe_depth_inserted", None),
        (f"{QUAD}/2/{MOVED}", "probe_depth_inserted", None),
    ]
    assert audit[2][3] == {
        "dev_eui": QUAD,
        "probe_channel": 2,
        "effective_from": MOVED,
        "depth_cm": 30.48,
        "source_uri": SOURCE,
    }
    lookup = (
        f"select depth_cm from {schema}.map_catalog_probe_depths where dev_eui = %s "
        "and probe_channel = %s and effective_from <= %s "
        "order by effective_from desc limit 1"
    )
    with connection, connection.cursor() as cursor:
        cursor.execute(
            f"select count(*) from {schema}.map_catalog_probe_depths "
            "where effective_from = '-infinity'"
        )
        assert cursor.fetchone() == (2,)
        for when, expected in (
            ("2019-01-01T00:00:00Z", 45.72),
            ("2027-03-01T17:29:59.999999Z", 45.72),
            (MOVED, 30.48),
        ):
            cursor.execute(lookup, (QUAD, 2, when))
            assert cursor.fetchone() == (expected,)


def test_a_reload_updates_changed_depths_and_keeps_rows_missing_from_the_file(catalog) -> None:
    """A rerun writes nothing, a correction updates, and a catalog-only row stays."""
    connection, schema = catalog
    sync_probe_depths(connection, schema, depths(*ORIGINAL), source_uri=SOURCE)
    again = sync_probe_depths(connection, schema, depths(*ORIGINAL), source_uri=SOURCE)
    assert again == {"inserted": 0, "updated": 0, "unchanged": 3, "catalog_only": []}
    assert len(audit_rows(connection, schema)) == 3
    corrected = depths(
        (QUAD, 2, [(None, 45.72), (MOVED, 25.4), ("2027-06-01T00:00:00Z", 30.48)])
    )
    result = sync_probe_depths(connection, schema, corrected, source_uri=SOURCE)
    assert result == {
        "inserted": 1,
        "updated": 1,
        "unchanged": 1,
        "catalog_only": [f"{SINGLE}/0/start"],
    }
    update, insert = audit_rows(connection, schema)[3:]
    assert update[:2] == (f"{QUAD}/2/{MOVED}", "probe_depth_updated")
    assert (update[2]["depth_cm"], update[3]["depth_cm"]) == (30.48, 25.4)
    assert insert[:3] == (f"{QUAD}/2/2027-06-01T00:00:00Z", "probe_depth_inserted", None)
    with connection, connection.cursor() as cursor:
        cursor.execute(f"select count(*) from {schema}.map_catalog_probe_depths")
        assert cursor.fetchone() == (4,)


@pytest.mark.parametrize(
    ("dev_eui", "channel", "start", "depth_cm", "error"),
    [
        (QUAD.upper(), 2, "-infinity", 45.72, psycopg2.errors.CheckViolation),
        (QUAD, 5, "-infinity", 45.72, psycopg2.errors.CheckViolation),
        (QUAD, 2, "-infinity", 0.0, psycopg2.errors.CheckViolation),
        (QUAD, 2, "-infinity", float("nan"), psycopg2.errors.CheckViolation),
        (QUAD, 2, "-infinity", float("inf"), psycopg2.errors.CheckViolation),
        (QUAD, 2, "infinity", 45.72, psycopg2.errors.CheckViolation),
        (QUAD, 2, "-infinity", 45.72, psycopg2.errors.UniqueViolation),
    ],
)
def test_the_table_rejects_rows_the_depth_file_rejects(
    catalog, dev_eui, channel, start, depth_cm, error
) -> None:
    """The table checks the DevEUI, channel, start, and depth, and keeps one row per start."""
    connection, schema = catalog
    sync_probe_depths(connection, schema, depths(*ORIGINAL), source_uri=SOURCE)
    with pytest.raises(error), connection, connection.cursor() as cursor:
        cursor.execute(
            f"insert into {schema}.map_catalog_probe_depths "
            "(dev_eui, probe_channel, effective_from, depth_cm, source_uri) "
            "values (%s, %s, %s, %s, %s)",
            (dev_eui, channel, start, depth_cm, SOURCE),
        )


def test_the_load_command_sends_the_depth_file_to_the_live_store(
    monkeypatch, tmp_path, capsys
) -> None:
    """load-probe-depths reads the file, needs the live store, and reports the counts."""
    path = tmp_path / "depths.json"
    path.write_text(json.dumps(depth_record(*ORIGINAL)))
    calls = []

    class FakeLiveStore:
        """Record the depths that the command sends."""

        def save_probe_depths(self, record: ProbeDepths, *, source_uri: str) -> dict:
            """Keep the change rows and give a fixed result."""
            calls.append((record.change_rows(), source_uri))
            return {"inserted": 3, "updated": 0, "unchanged": 0, "catalog_only": []}

    def live_store(*, store_kind: str | None) -> FakeLiveStore:
        """Give the fake store for the live kind only."""
        assert store_kind == "live"
        return FakeLiveStore()

    monkeypatch.setattr(
        cli_reference_commands._catalog_backends,
        "live_catalog_store_from_settings",
        live_store,
    )
    argv = ["--store-kind", "live", "load-probe-depths", "--source", str(path)]
    assert ingestion_main(argv) == 0
    assert json.loads(capsys.readouterr().out) == {
        "source": str(path),
        "probe_count": 2,
        "change_count": 3,
        "inserted": 3,
        "updated": 0,
        "unchanged": 0,
        "catalog_only": [],
    }
    assert calls == [(depths(*ORIGINAL).change_rows(), str(path))]
    # Without --source, the command reads the depth file next to the depth module.
    assert ingestion_main(["--store-kind", "live", "load-probe-depths"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["source"], report["probe_count"]) == (
        SOURCE,
        len(load_probe_depths().probes()),
    )
    assert calls[-1][1] == SOURCE
