"""Preserve packet storage diagnostic traces and standalone stdin execution."""

from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import subprocess
from textwrap import dedent
from types import SimpleNamespace

import pytest

from sensors.chirpstack.local_archive import (
    delivery_contracts,
    delivery_sinks,
    integration_repository,
    postgres_connection,
    thingsboard_verification,
)

ROOT = Path(__file__).resolve().parents[2]
PAYLOAD = ROOT / "sensors/diagnostics/packet_permanent/storage_verification_payload.py"
FIXTURE = ROOT / "tests/fixtures/packet_storage_traces.json"
SELECTIONS = ("shadow", "renamed")
CASES = (
    "ok",
    "empty",
    "not_stored",
    "storage_error",
    "storage_error_details",
    "missing_token",
    "missing_device_id",
    "missing_api_key",
    "config_error",
    "integration_error",
    "snapshot_error",
    "sql_error",
    "replay_error",
    "sanitize_error",
)


def storage_trace(monkeypatch, source, selection, case):
    """Capture exact query, lifecycle, filtering, results, and exception order."""
    calls = []
    rows = []
    for i, eui in enumerate(("1111111111111111", "a8404117585fd05d", "A8404117585FD05D")):
        row = [None] * 25
        row[0], row[10], row[11], row[15] = i, f"device-{i}", eui, 10 + i
        rows.append(tuple(row))
    if case == "empty":
        rows = []

    class Cursor:
        def execute(self, *args):
            calls.append(["execute", args])
            if case == "sql_error" and args[0].startswith("SELECT"):
                raise RuntimeError("query failed")

        def fetchall(self):
            calls.append(["fetchall"])
            return rows

    class Connection:
        @contextmanager
        def cursor(self):
            calls.append(["cursor enter"])
            try:
                yield Cursor()
            finally:
                calls.append(["cursor exit"])

    @contextmanager
    def connect(dsn):
        calls.append(["connect", dsn])
        try:
            yield Connection()
        finally:
            calls.append(["connection exit"])

    def replay(row, **kwargs):
        calls.append(["replay", row, kwargs])
        if case == "replay_error":
            raise ValueError("replay failed")
        return SimpleNamespace(device_name=row[10], dev_eui=row[11], f_cnt=row[15])

    def sanitize(item):
        calls.append(["sanitize", item.dev_eui])
        if case == "sanitize_error":
            raise ValueError("sanitize failed")
        return item

    def configuration(eui):
        calls.append(["configuration", eui])
        if case == "config_error":
            raise ValueError("configuration failed")
        variables = {"ThingsBoardAccessToken": "synthetic-token"}
        if case != "missing_device_id":
            variables["ThingsBoardDeviceId"] = "synthetic-device-id"
        if case == "missing_token":
            variables.pop("ThingsBoardAccessToken")
        return SimpleNamespace(variables=variables)

    def snapshot():
        calls.append(["snapshot"])
        if case == "snapshot_error":
            raise ValueError("snapshot failed")

    def repository(*args):
        calls.append(["repository", args])
        return SimpleNamespace(
            snapshot_integrations=snapshot, device_integrations=configuration
        )

    def integration(config, sink):
        calls.append(["integration", sink])
        if case == "integration_error":
            raise ValueError("integration failed")
        return {"server": "https://synthetic.invalid"}

    def config_text(config, key):
        calls.append(["config_text", key])
        return config[key]

    def is_stored(item, **kwargs):
        calls.append(["is_stored", item.dev_eui, kwargs])
        if case in {"storage_error", "storage_error_details"}:
            error = OSError("storage failed")
            if case == "storage_error_details":
                error.code = 503
                error.url = "https://synthetic.invalid/failure"
            raise error
        return case != "not_stored"

    monkeypatch.setenv("ARCHIVE_POSTGRES_DSN", "synthetic-archive")
    monkeypatch.setenv("CHIRPSTACK_CORE_POSTGRES_DSN", "synthetic-core")
    monkeypatch.setenv("ARCHIVE_THINGSBOARD_API_KEY", "synthetic-api-key")
    if case == "missing_api_key":
        monkeypatch.delenv("ARCHIVE_THINGSBOARD_API_KEY")
    monkeypatch.setattr(postgres_connection, "open_postgres_connection", connect)
    monkeypatch.setattr(delivery_contracts, "replay_item_from_row", replay)
    monkeypatch.setattr(delivery_sinks, "_sanitized_item", sanitize)
    monkeypatch.setattr(integration_repository, "ArchiveIntegrationRepository", repository)
    monkeypatch.setattr(delivery_sinks, "_integration", integration)
    monkeypatch.setattr(delivery_sinks, "_config_text", config_text)
    monkeypatch.setattr(thingsboard_verification, "is_stored", is_stored)
    monkeypatch.setattr(sys, "argv", ["-", selection])
    output, failure = StringIO(), None
    with redirect_stdout(output):
        try:
            exec(compile(source, "<remote-stdin>", "exec"), {"__name__": "__main__"})
        except Exception as error:
            failure = [type(error).__name__, str(error)]
    return json.loads(
        json.dumps({"calls": calls, "output": output.getvalue(), "failure": failure})
    )


@pytest.mark.parametrize("selection", SELECTIONS)
@pytest.mark.parametrize("case", CASES)
def test_packet_storage_preserves_frozen_trace(monkeypatch, selection, case):
    """Match the original scripts, including exact SQL bytes and detailed renamed errors."""
    expected = json.loads(FIXTURE.read_text())["traces"][selection][case]
    assert storage_trace(monkeypatch, PAYLOAD.read_text(), selection, case) == expected


def test_packet_storage_rejects_unknown_selector_before_query(monkeypatch):
    """Reject a typo without querying the archive or refreshing integration snapshots."""
    actual = storage_trace(monkeypatch, PAYLOAD.read_text(), "unknown", "ok")
    assert actual == {
        "calls": [],
        "output": "",
        "failure": ["ValueError", "Unknown packet storage selection: unknown"],
    }


@pytest.mark.parametrize("selection", ["shadow", "renamed", None])
def test_packet_storage_runs_from_stdin_without_repository_files(tmp_path, selection):
    """Execute the complete payload with only the pre-existing service imports available."""
    bootstrap = dedent(
        """
        import os, sys, types
        from types import SimpleNamespace
        os.environ.clear()
        os.environ.update(ARCHIVE_POSTGRES_DSN='synthetic-archive',
                          CHIRPSTACK_CORE_POSTGRES_DSN='synthetic-core',
                          ARCHIVE_THINGSBOARD_API_KEY='synthetic-api-key')
        names = ['sensors', 'sensors.chirpstack', 'sensors.chirpstack.local_archive']
        names += ['sensors.chirpstack.local_archive.' + leaf for leaf in
                  ['postgres_connection', 'delivery_contracts', 'integration_repository',
                   'delivery_sinks', 'thingsboard_verification']]
        for name in names:
            module = types.ModuleType(name)
            module.__path__ = []
            sys.modules[name] = module
            if '.' in name:
                parent, leaf = name.rsplit('.', 1)
                setattr(sys.modules[parent], leaf, module)
        archive = sys.modules['sensors.chirpstack.local_archive']
        rows = []
        for i, eui in enumerate(('1111111111111111', 'a8404117585fd05d', 'A8404117585FD05D')):
            row = [None] * 25
            row[0], row[10], row[11], row[15] = i, f'device-{i}', eui, 10 + i
            rows.append(tuple(row))
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def execute(self, *_): pass
            def fetchall(self): return rows
        class Connection(Cursor):
            def cursor(self): return Cursor()
        archive.postgres_connection.open_postgres_connection = lambda _: Connection()
        archive.delivery_contracts.replay_item_from_row = lambda row, **kw: SimpleNamespace(
            device_name=row[10], dev_eui=row[11], f_cnt=row[15])
        archive.delivery_sinks._sanitized_item = lambda item: item
        repository = lambda *args: SimpleNamespace(
            snapshot_integrations=lambda: None,
            device_integrations=lambda eui: SimpleNamespace(variables={
                'ThingsBoardAccessToken':'synthetic-token',
                'ThingsBoardDeviceId':'synthetic-device-id'}))
        archive.integration_repository.ArchiveIntegrationRepository = repository
        archive.delivery_sinks._integration = lambda config, sink: {'server':'https://synthetic.invalid'}
        archive.delivery_sinks._config_text = lambda config, key: config[key]
        archive.thingsboard_verification.is_stored = lambda item, **kwargs: True
        """
    )
    command = [sys.executable, "-I", "-"]
    if selection is not None:
        command.append(selection)
    result = subprocess.run(
        command,
        input=bootstrap + PAYLOAD.read_text(),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    assert result.stderr == ""
    assert (
        result.stdout
        == json.loads(FIXTURE.read_text())["traces"][selection or "shadow"]["ok"]["output"]
    )
