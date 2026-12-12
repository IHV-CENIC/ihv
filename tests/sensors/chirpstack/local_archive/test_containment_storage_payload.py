"""Verify standalone storage payload behavior without database or network access."""

from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from sensors.chirpstack.local_archive import (
    delivery_contracts,
    delivery_sinks,
    integration_repository,
    postgres_connection,
    thingsboard_verification,
)

ROOT = Path(__file__).resolve().parents[4]
PAYLOAD = ROOT / "security/operations/credential_containment/storage_verification_payload.py"
SELECTIONS = ("fixed-frames", "latest", "assurance")
CASES = (
    "ok",
    "empty",
    "short",
    "not_stored",
    "storage_error",
    "wrong_server",
    "config_error",
    "sql_error",
    "missing_token",
)


def storage_trace(monkeypatch, source, selection, case):
    """Capture query, lifecycle, verification, output, and failure ordering."""

    calls = []
    count = 0 if case == "empty" else 24 if case == "short" else 25
    rows = [(i, None, None, f"time-{i}") for i in range(count)]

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
        return SimpleNamespace(
            device_name=f"device-{row[0]}", dev_eui=f"eui-{row[0]}", f_cnt=row[0]
        )

    def sanitized(item):
        calls.append(["sanitize", item.dev_eui])
        return item

    def configuration(eui):
        calls.append(["configuration", eui])
        if case == "config_error":
            raise ValueError("configuration failed")
        return SimpleNamespace(
            variables={}
            if case == "missing_token"
            else {
                "ThingsBoardAccessToken": "synthetic-token",
                "ThingsBoardDeviceId": "synthetic-id",
            }
        )

    def repository(*args):
        calls.append(["repository", args])
        return SimpleNamespace(device_integrations=configuration)

    def integration(config, sink):
        calls.append(["integration", sink])
        return {
            "server": "http://wrong"
            if case == "wrong_server"
            else "https://tb.nrp-nautilus.io"
        }

    def config_text(config, key):
        calls.append(["config_text", key])
        return config[key]

    def is_stored(item, **kwargs):
        calls.append(["is_stored", item.dev_eui, kwargs])
        if case == "storage_error":
            raise OSError("storage failed")
        return case != "not_stored"

    monkeypatch.setenv("ARCHIVE_POSTGRES_DSN", "synthetic-archive")
    monkeypatch.setenv("CHIRPSTACK_CORE_POSTGRES_DSN", "synthetic-core")
    monkeypatch.setenv("ARCHIVE_THINGSBOARD_API_KEY", "synthetic-read-key")
    monkeypatch.setattr(postgres_connection, "open_postgres_connection", connect)
    monkeypatch.setattr(delivery_contracts, "replay_item_from_row", replay)
    monkeypatch.setattr(delivery_sinks, "_sanitized_item", sanitized)
    monkeypatch.setattr(integration_repository, "ArchiveIntegrationRepository", repository)
    monkeypatch.setattr(delivery_sinks, "_integration", integration)
    monkeypatch.setattr(delivery_sinks, "_config_text", config_text)
    monkeypatch.setattr(thingsboard_verification, "is_stored", is_stored)
    monkeypatch.setattr(sys, "argv", ["-", selection])
    output = StringIO()
    failure = None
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
def test_standalone_storage_payload_preserves_observations(monkeypatch, selection, case):
    """Keep exact SQL, report fields, and exception boundaries for each selection."""

    trace = storage_trace(monkeypatch, PAYLOAD.read_text(), selection, case)
    queries = json.loads(
        (ROOT / "tests/fixtures/containment_storage_queries.json").read_text()
    )
    actual_queries = [call[1] for call in trace["calls"] if call[0] == "execute"]
    assert actual_queries == [
        ["SET TRANSACTION READ ONLY"],
        ["SET LOCAL statement_timeout='20s'"],
        queries[selection],
    ]
    failure = trace["failure"]
    assert failure == (
        None
        if case == "ok"
        else ["ValueError", "configuration failed"]
        if case == "config_error"
        else ["RuntimeError", "query failed"]
        if case == "sql_error"
        else ["AssertionError", ""]
        if case == "wrong_server"
        else ["AssertionError", "Fleet storage verification did not pass"]
    )
    expected = []
    if case not in {"empty", "wrong_server", "config_error", "sql_error"}:
        for index in range(24 if case == "short" else 25):
            if case in {"storage_error", "missing_token"}:
                result = {
                    "name": f"device-{index}",
                    "error_type": "OSError" if case == "storage_error" else "KeyError",
                }
            else:
                result = {
                    "name": f"device-{index}",
                    "dev_eui": f"eui-{index}",
                    "frame_counter": index,
                }
                if selection == "assurance":
                    result["observation_time"] = f"time-{index}"
                result["stored"] = case != "not_stored"
            expected.append(json.dumps(result) + "\n")
    assert trace["output"] == "".join(expected)
    assert trace["calls"].index(["connection exit"]) < next(
        (index for index, call in enumerate(trace["calls"]) if call[0] == "repository"),
        len(trace["calls"]),
    )
