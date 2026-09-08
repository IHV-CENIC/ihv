"""Recovery contracts exercised with real PostgreSQL and isolated Influx transports."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import psycopg2
import pytest

from dashboard.influxdb.runtime import bridge, metadata_payload


@pytest.fixture(scope="module")
def postgres_socket():
    """Run an isolated database over a private Unix socket, with no TCP listener."""
    initdb = shutil.which("initdb")
    pg_config = shutil.which("pg_config")
    configured = os.getenv("INFLUX_TEST_POSTGRES_BIN")
    if configured:
        bindir = Path(configured)
    elif initdb:
        bindir = Path(initdb).resolve().parent
    elif pg_config:
        bindir = Path(subprocess.check_output([pg_config, "--bindir"], text=True).strip())
    else:
        pytest.skip("PostgreSQL server tools are required for runtime database tests")
    if not (bindir / "postgres").exists():
        pytest.skip("PostgreSQL server binary is unavailable")
    with tempfile.TemporaryDirectory(prefix="ihv-pg-", dir="/tmp") as root:
        data = Path(root) / "data"
        subprocess.run(
            [
                str(bindir / "initdb"),
                "-D",
                str(data),
                "-A",
                "trust",
                "-U",
                "testuser",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        with (Path(root) / "postgres.log").open("w") as output:
            process = subprocess.Popen(
                [str(bindir / "postgres"), "-D", str(data), "-k", root, "-h", "", "-F"],
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(100):
                    try:
                        connection = psycopg2.connect(
                            host=root, user="testuser", dbname="postgres"
                        )
                        connection.close()
                        break
                    except psycopg2.OperationalError:
                        if process.poll() is not None:
                            pytest.fail((Path(root) / "postgres.log").read_text())
                        time.sleep(0.05)
                else:
                    pytest.fail("temporary PostgreSQL did not start")
                yield root
            finally:
                process.terminate()
                process.wait(timeout=15)


@pytest.fixture
def database(postgres_socket, monkeypatch):
    for name, value in {
        "PG_HOST": postgres_socket,
        "PG_DB": "postgres",
        "PG_USER": "testuser",
        "PG_PASS": "",
        "PG_SSLMODE": "disable",
    }.items():
        monkeypatch.setattr(bridge, name, value)
    with bridge.timescale_connection() as connection, connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA IF EXISTS telemetry CASCADE")
    bridge.ensure_schema()
    return bridge


def record(stamp, value=12):
    return SimpleNamespace(
        values={"device_name": "sensor-a", "_field": "temperature", "_value": value},
        get_measurement=lambda: "weather",
        get_field=lambda: "temperature",
        get_value=lambda: value,
        get_time=lambda: stamp,
    )


def put_rows(target, stamps):
    with bridge.timescale_connection() as connection, connection.cursor() as cursor:
        bridge.flush(cursor, [bridge.record_to_row(record(stamp), target) for stamp in stamps])


def read_repair_state(target, hour):
    return bridge.repair_states(target, hour).get(hour, bridge.RepairState())


def test_target_identity_and_schema_preserve_legacy(database):
    stamp = datetime.now(timezone.utc)
    targets = [
        bridge.BucketTarget("org-a", "same"),
        bridge.BucketTarget("org-b", "same"),
        bridge.BucketTarget("org-a", "different"),
    ]
    with bridge.timescale_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "CREATE TABLE telemetry.device_telemetry (time timestamptz, marker text)"
        )
        cursor.execute(
            "INSERT INTO telemetry.device_telemetry VALUES (%s, 'legacy')", (stamp,)
        )
    bridge.ensure_schema()
    for target in targets:
        put_rows(target, [stamp, stamp])
        bridge.set_watermark(target, stamp)
        bridge.start_repair(target, stamp)
    with bridge.timescale_connection() as connection, connection.cursor() as cursor:
        cursor.execute(f"SELECT organization, bucket FROM {bridge.TABLE} ORDER BY 1, 2")
        assert cursor.fetchall() == sorted(targets)
        cursor.execute("SELECT marker FROM telemetry.device_telemetry")
        assert cursor.fetchall() == [("legacy",)]
    assert [bridge.get_watermark(target) for target in targets] == [stamp] * 3
    assert [read_repair_state(target, stamp)[0] for target in targets] == [1] * 3
    unknown = bridge.BucketTarget("new-org", "same")
    assert bridge.get_watermark(unknown) is None
    assert read_repair_state(unknown, stamp)[0] == 0


def test_target_bootstrap_ignores_other_targets_latest_time(database):
    now = datetime.now(timezone.utc)
    target = bridge.BucketTarget("org-a", 'bucket"quoted')
    other = bridge.BucketTarget("org-b", "recent")
    put_rows(other, [now])
    bridge.set_watermark(other, now)
    earliest = now - timedelta(days=90)
    client = MagicMock()
    client.query_api().query.return_value = [SimpleNamespace(records=[record(earliest)])]
    assert bridge.bootstrap_watermark(client, target) == earliest
    assert bridge.get_watermark(target) == earliest
    call = client.query_api().query.call_args
    assert call.kwargs == {"org": "org-a"}
    assert 'from(bucket: "bucket\\"quoted")' in call.args[0]
    assert "range(start: 0," in call.args[0]
    # Restart reads the persisted target watermark; progress cannot move backward.
    bridge.set_watermark(target, earliest - timedelta(days=1))
    assert bridge.get_watermark(target) == earliest


def test_empty_target_bootstrap_is_persisted(database):
    target = bridge.BucketTarget("org-a", "empty")
    client = MagicMock()
    client.query_api().query.return_value = []
    before = datetime.now(timezone.utc)
    stamp = bridge.bootstrap_watermark(client, target)
    assert before <= stamp <= datetime.now(timezone.utc)
    assert bridge.get_watermark(target) == stamp


def prepare_repair(monkeypatch, points=5):
    target = bridge.BucketTarget("org-a", "ihv")
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(
        hours=2
    )
    put_rows(target, [hour + timedelta(seconds=index) for index in range(points)])
    bridge.set_watermark(target, datetime.now(timezone.utc))
    monkeypatch.setattr(bridge, "REVERSE_MIN_GAP", 1)
    monkeypatch.setattr(bridge, "REVERSE_MAX_POINTS", 2)
    monkeypatch.setattr(bridge, "hourly_counts_influx", lambda *args: {})
    monkeypatch.setattr(bridge, "influx_field_types", lambda *args: {})
    client = MagicMock()
    writer = client.write_api.return_value.__enter__.return_value
    return target, hour, client, writer


def test_reverse_cap_resumes_without_replaying_or_charging_deferred_work(
    database, monkeypatch
):
    target, hour, client, writer = prepare_repair(monkeypatch)
    # Another target with the same bucket must never enter these repair batches.
    put_rows(bridge.BucketTarget("other-org", target.bucket), [hour])
    assert bridge.sync_reverse(client, target) == 2
    assert read_repair_state(target, hour)[:2] == (1, True)
    assert bridge.sync_reverse(client, target) == 2
    assert read_repair_state(target, hour)[:2] == (1, True)
    # A started pass must finish even after it crosses the loss-ratio threshold.
    monkeypatch.setattr(bridge, "hourly_counts_influx", lambda *args: {hour: 4})
    assert bridge.sync_reverse(client, target) == 1
    assert read_repair_state(target, hour) == bridge.RepairState(1, False, None)
    lines = [
        point.to_line_protocol()
        for call in writer.write.call_args_list
        for point in call.kwargs["record"]
    ]
    assert len(lines) == len(set(lines)) == 5
    assert all(
        call.kwargs["org"] == target.organization and call.kwargs["bucket"] == target.bucket
        for call in writer.write.call_args_list
    )
    client.write_api.assert_called_with(write_options=bridge.SYNCHRONOUS)
    # Zero budget must not charge another attempt or issue writes.
    monkeypatch.setattr(bridge, "REVERSE_MAX_POINTS", 0)
    writer.reset_mock()
    assert bridge.sync_reverse(client, target) == 0
    assert read_repair_state(target, hour)[0] == 1
    writer.write.assert_not_called()


def test_reverse_write_failure_has_no_acknowledged_cursor_and_retries_are_bounded(
    database, monkeypatch
):
    target, hour, client, writer = prepare_repair(monkeypatch)
    writer.write.side_effect = RuntimeError("write failed")
    for count in range(1, bridge.REVERSE_MAX_ATTEMPTS + 1):
        with pytest.raises(RuntimeError, match="write failed"):
            bridge.sync_reverse(client, target)
        assert read_repair_state(target, hour) == bridge.RepairState(count, False, None)
    assert bridge.sync_reverse(client, target) == 0
    assert writer.write.call_count == bridge.REVERSE_MAX_ATTEMPTS
    assert client.write_api.return_value.__exit__.call_count == bridge.REVERSE_MAX_ATTEMPTS


def test_reverse_defers_later_hour_without_an_attempt(database, monkeypatch):
    target, hour, client, _ = prepare_repair(monkeypatch, points=2)
    later = hour + timedelta(hours=1)
    put_rows(target, [later])
    assert bridge.sync_reverse(client, target) == 2
    assert read_repair_state(target, later)[0] == 0


@pytest.mark.parametrize("first_hour_points", [1, 3])
def test_reverse_shares_point_budget_across_hours(database, monkeypatch, first_hour_points):
    """A later hour receives only the target's remaining write budget."""
    target, hour, client, writer = prepare_repair(monkeypatch, points=first_hour_points)
    later = hour + timedelta(hours=1)
    put_rows(target, [later + timedelta(seconds=index) for index in range(5)])
    monkeypatch.setattr(bridge, "REVERSE_MAX_POINTS", 4)

    assert bridge.sync_reverse(client, target) == 4
    assert [len(call.kwargs["record"]) for call in writer.write.call_args_list] == [
        first_hour_points,
        4 - first_hour_points,
    ]
    assert read_repair_state(target, hour) == bridge.RepairState(1, False, None)
    state = read_repair_state(target, later)
    assert state[:2] == (1, True)
    assert state.cursor.time == later + timedelta(seconds=3 - first_hour_points)


def envelope(parts, closed=True):
    body = b""
    for name, payload in parts:
        body += (
            b'--boundary\r\nContent-Disposition: form-data; name="'
            + name.encode()
            + b'"\r\n\r\n'
            + payload
            + b"\r\n"
        )
    if closed:
        body += b"--boundary--\r\n"
    return "multipart/form-data; boundary=boundary", body


def valid_bolt(size=4096):
    return b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"a" * (size - 20)


@pytest.mark.parametrize(
    "parts,closed",
    [
        ([("sql", b"data")], True),
        ([("kv", valid_bolt()), ("kv", valid_bolt())], True),
        ([("../kv", valid_bolt())], True),
        ([("kv", valid_bolt())], False),
    ],
)
def test_metadata_rejects_missing_duplicate_unsafe_or_truncated_parts(parts, closed):
    with pytest.raises(RuntimeError):
        metadata_payload.parse_metadata(*envelope(parts, closed))


def test_metadata_requires_multipart_and_enforces_size(monkeypatch):
    with pytest.raises(RuntimeError, match="multipart"):
        metadata_payload.parse_metadata("application/octet-stream", valid_bolt())
    monkeypatch.setattr(metadata_payload, "MAX_METADATA_BYTES", 10)
    with pytest.raises(RuntimeError, match="exceeds"):
        metadata_payload.parse_metadata(*envelope([("kv", valid_bolt())]))
    with pytest.raises(RuntimeError, match="exceeds"):
        metadata_payload.verify_bolt(valid_bolt())


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        valid_bolt(4095),
        b"\0" * 4096,
        b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"\0" * 8192,
        b"a" * 65536 + metadata_payload.BOLT_MAGIC,
    ],
)
def test_raw_bolt_rejects_invalid_boundaries(payload):
    with pytest.raises(RuntimeError):
        metadata_payload.verify_bolt(payload)


def test_raw_bolt_accepts_minimum_and_magic_window_boundary():
    assert metadata_payload.verify_bolt(valid_bolt())
    assert metadata_payload.verify_bolt(b"a" * 65532 + metadata_payload.BOLT_MAGIC)


@pytest.fixture
def watchdog(monkeypatch):
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
    module = importlib.import_module("dashboard.influxdb.runtime.watchdog")
    monkeypatch.setattr(module, "problems", [])
    monkeypatch.setattr(module, "notes", [])
    return module


def test_watchdog_rejects_zeroed_kv_despite_large_sql_part(watchdog, monkeypatch):
    damaged = b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"\0" * 8192
    parts = metadata_payload.parse_metadata(
        *envelope([("kv", damaged), ("sql", b"a" * 20000)])
    )
    monkeypatch.setattr(watchdog, "fetch_metadata", lambda *args: parts)
    watchdog.check_bolt()
    assert len(watchdog.problems) == 1
    assert "all zeros" in watchdog.problems[0]
    assert not watchdog.notes


def test_watchdog_and_snapshot_share_raw_contract(watchdog, monkeypatch, tmp_path):
    snapshot = importlib.import_module("dashboard.influxdb.runtime.snapshot_metadata")
    monkeypatch.setattr(snapshot, "fetch_metadata", lambda *args: {"kv": valid_bolt(4095)})
    monkeypatch.setattr(snapshot, "DESTS", [str(tmp_path)])
    with pytest.raises(RuntimeError, match="small"):
        snapshot.main()
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(watchdog, "fetch_metadata", lambda *args: {"kv": valid_bolt()})
    watchdog.check_bolt()
    assert not watchdog.problems


@pytest.mark.parametrize(
    "state,expected",
    [
        ("missing", "missing watermark"),
        ("stalled", "stopped advancing"),
        ("unwritten", "stopped advancing"),
        ("catchup", None),
        ("current", None),
    ],
)
def test_watchdog_checks_persisted_progress_per_target(
    database, watchdog, monkeypatch, state, expected
):
    target = bridge.BucketTarget("org-a", "ihv")
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(watchdog, "InfluxDBClient", MagicMock())
    monkeypatch.setattr(bridge, "discover_targets", lambda client: [target])
    if state != "missing":
        bridge.set_watermark(target, now if state == "current" else now - timedelta(days=30))
        if state in ("stalled", "unwritten"):
            column = "advanced_at" if state == "stalled" else "updated_at"
            with bridge.timescale_connection() as connection, connection.cursor() as cursor:
                cursor.execute(
                    f"UPDATE {bridge.STATE_TABLE} SET {column}=%s", (now - timedelta(hours=1),)
                )
    watchdog.check_bridge()
    if expected:
        assert len(watchdog.problems) == 1
        assert expected in watchdog.problems[0]
    else:
        assert not watchdog.problems
        assert len(watchdog.notes) == 1


def test_watchdog_reports_database_failure(watchdog, monkeypatch):
    monkeypatch.setattr(watchdog, "InfluxDBClient", MagicMock())
    monkeypatch.setattr(
        bridge, "discover_targets", lambda client: [bridge.BucketTarget("org-a", "ihv")]
    )

    @contextmanager
    def unavailable():
        raise RuntimeError("database unavailable")
        yield

    monkeypatch.setattr(bridge, "timescale_connection", unavailable)
    watchdog.check_bridge()
    assert "database unavailable" in watchdog.problems[0]


def test_watchdog_rechecks_snapshot_bytes(watchdog, monkeypatch, tmp_path):
    import gzip

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    snapshot = tmp_path / stamp
    snapshot.mkdir()
    (snapshot / "OK").write_text("previously accepted")
    # A saved marker cannot make an undersized Bolt payload valid.
    with gzip.open(snapshot / "kv.gz", "wb") as output:
        output.write(valid_bolt(4095))
    monkeypatch.setattr(watchdog, "SNAP_DIRS", [str(tmp_path)])
    watchdog.check_snapshots()
    assert len(watchdog.problems) == 1
    assert "small" in watchdog.problems[0]


def test_metadata_fetch_checks_actual_content_type_and_bounded_body(monkeypatch):
    content_type, body = envelope([("kv", valid_bolt()), ("sql", b"sqlite")])
    response = MagicMock()
    response.headers.get.return_value = content_type
    response.read.return_value = body
    opener = MagicMock()
    opener.return_value.__enter__.return_value = response
    monkeypatch.setattr(metadata_payload.urllib.request, "urlopen", opener)
    assert (
        metadata_payload.fetch_metadata("http://primary", "test-token")["kv"] == valid_bolt()
    )
    response.read.assert_called_once_with(metadata_payload.MAX_METADATA_BYTES + 1)
    assert opener.call_args.args[0].full_url == "http://primary/api/v2/backup/metadata"


def test_bridge_and_watchdog_use_primary_and_matching_database_settings():
    import yaml

    root = Path(bridge.__file__).parent
    deployment = yaml.safe_load((root / "influxdb-timescaledb-bridge.yaml").read_text())
    cronjob = yaml.safe_load((root / "influxdb-watchdog.yaml").read_text())
    bridge_env = {
        item["name"]: item
        for item in deployment["spec"]["template"]["spec"]["containers"][0]["env"]
    }
    watchdog_env = {
        item["name"]: item
        for item in cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][
            0
        ]["env"]
    }
    assert (
        bridge_env["INFLUXDB_URL"]["value"]
        == watchdog_env["PRIMARY_HOST"]["value"]
        == "http://nrp-thingsboard-influxdb-influxdb2:80"
    )
    for key in ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        assert bridge_env[key] == watchdog_env[key]


def test_all_standalone_programs_import_from_image_layout(tmp_path):
    import sys

    root = Path(bridge.__file__).parent
    for source in root.glob("*.py"):
        shutil.copy2(source, tmp_path)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import runpy; [runpy.run_path(name + '.py', run_name='image_check') "
            "for name in ('bridge', 'snapshot_metadata', 'reconcile_standby', 'watchdog')]",
        ],
        cwd=tmp_path,
        env={**os.environ, "INFLUX_TOKEN": "test-token", "PYTHONPATH": str(tmp_path)},
        check=True,
        capture_output=True,
        timeout=20,
    )


def test_partial_failure_above_loss_ratio_resumes_acknowledged_cursor(database, monkeypatch):
    target, hour, client, writer = prepare_repair(monkeypatch, points=1500)
    monkeypatch.setattr(bridge, "REVERSE_MAX_POINTS", 1500)
    writer.write.side_effect = [None, RuntimeError("later batch failed")]
    with pytest.raises(RuntimeError, match="later batch failed"):
        bridge.sync_reverse(client, target)
    state = read_repair_state(target, hour)
    assert state.attempts == 1
    assert not state.in_progress
    assert state.cursor is not None
    assert state.cursor.time == hour + timedelta(seconds=999)
    # The acknowledged 1000 points exceed half of 1500, but the pass is unfinished.
    monkeypatch.setattr(bridge, "hourly_counts_influx", lambda *args: {hour: 1000})
    writer.write.side_effect = None
    assert bridge.sync_reverse(client, target) == 500
    assert read_repair_state(target, hour) == bridge.RepairState(2, False, None)
    assert len(writer.write.call_args.kwargs["record"]) == 500


@pytest.mark.parametrize("exhausted", [False, True])
def test_first_partial_hour_keeps_existing_cursor_and_attempt_limit(
    database, monkeypatch, exhausted
):
    now = datetime(2026, 9, 7, 12, 30, tzinfo=timezone.utc)
    hour = now.replace(hour=10, minute=0)
    target = bridge.BucketTarget("org-a", "boundary")
    stamps = [hour + timedelta(minutes=40), hour + timedelta(minutes=41)]
    put_rows(target, stamps)
    bridge.set_watermark(target, now)
    monkeypatch.setattr(bridge, "datetime", SimpleNamespace(now=lambda tz: now))
    monkeypatch.setattr(bridge, "RECONCILE_WINDOW_H", 2)
    monkeypatch.setattr(bridge, "REVERSE_MIN_GAP", 1)
    monkeypatch.setattr(bridge, "hourly_counts_influx", lambda *args: {})
    monkeypatch.setattr(bridge, "influx_field_types", lambda *args: {})
    if exhausted:
        for _ in range(bridge.REVERSE_MAX_ATTEMPTS):
            bridge.start_repair(target, hour)
            bridge.checkpoint_repair(target, hour, None, in_progress=False)
    else:
        bridge.start_repair(target, hour)
        bridge.checkpoint_repair(
            target, hour, bridge.RepairCursor(stamps[0], "sensor-a", "weather.temperature")
        )
    client = MagicMock()
    writer = client.write_api.return_value.__enter__.return_value
    # The rolling query starts at 10:30, but persisted state belongs to 10:00.
    assert bridge.sync_reverse(client, target) == (0 if exhausted else 1)
    if exhausted:
        writer.write.assert_not_called()
        assert read_repair_state(target, hour).attempts == bridge.REVERSE_MAX_ATTEMPTS
    else:
        assert len(writer.write.call_args.kwargs["record"]) == 1
        assert read_repair_state(target, hour) == bridge.RepairState(1, False, None)
