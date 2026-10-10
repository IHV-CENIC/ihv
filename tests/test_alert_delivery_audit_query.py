"""Exercise bounded audit queries across the active archive and retained history."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import subprocess
import sys
from typing import Any

import pytest

from k8s import alert_delivery_audit_query as query
from map import postgres_runtime


@pytest.mark.parametrize(
    ("source", "resource", "prefix"),
    [
        ("archive", "deployment/ihv-alert-audit", "SENSOR_INGESTION_POSTGRES"),
        ("map-history", "deployment/map-field-capture-api", "FIELD_CAPTURE_POSTGRES"),
    ],
)
def test_selected_application_query_preserves_rows_and_bounds(
    source: str, resource: str, prefix: str
) -> None:
    """Select the live consumer without moving credentials outside its container."""

    rows = '{"deliveryId":"prepared","smtpAcceptedAt":null}\n'
    calls = []

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        calls.append((command, options))
        return subprocess.CompletedProcess(command, 0, rows)

    since = "2026-10-01T00:00:00Z'; SELECT secret; --"
    assert (
        query.query_audit(source, namespace="ihv-cenic", since=since, limit=7, run=run) == rows
    )
    command, options = calls[0]
    assert command[:6] == ["kubectl", "-n", "ihv-cenic", "exec", "-i", resource]
    assert command[6:11] == ["-c", "api", "--", "python", "-"]
    assert command[11:] == [prefix, since, "7", query.AUDIT_SQL]
    assert options == {
        "input": query.REMOTE_PROGRAM,
        "text": True,
        "capture_output": True,
        "check": True,
        "timeout": 35,
    }
    assert since not in query.AUDIT_SQL
    assert "PASSWORD" not in " ".join(command)


def test_explicit_legacy_resource_keeps_psql_parameter_binding() -> None:
    """Preserve the original resource override and add server-side read deadlines."""

    calls = []

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        calls.append((command, options))
        return subprocess.CompletedProcess(command, 0, "")

    assert (
        query.query_audit(
            "legacy",
            namespace="other",
            since="2026-10-01",
            limit=1000,
            legacy_resource="pod/retained-map",
            run=run,
        )
        == ""
    )
    command, options = calls[0]
    assert command[:9] == [
        "kubectl",
        "-n",
        "other",
        "exec",
        "-i",
        "pod/retained-map",
        "-c",
        "postgis",
        "--",
    ]
    assert "--set=audit_since=2026-10-01" in command
    assert "--set=audit_limit=1000" in command
    assert any("default_transaction_read_only=on" in arg for arg in command)
    assert ":'audit_since'::timestamptz" in options["input"]
    assert "limit :audit_limit" in options["input"]
    assert "%(audit_since)s" not in options["input"]


@pytest.mark.parametrize("output", ["not-json\n", "[]\n", "{}\n{}\n"])
def test_invalid_or_excess_output_is_not_published(output: str) -> None:
    """Reject incomplete transport output before the CLI prints any rows."""

    with pytest.raises(ValueError):
        query.query_audit(
            "archive",
            namespace="ihv-cenic",
            since="2026-10-01",
            limit=1,
            run=lambda *args, **kwargs: subprocess.CompletedProcess([], 0, output),
        )


@pytest.mark.parametrize("limit", [0, 1001, -1])
def test_invalid_limit_prevents_transport(limit: int) -> None:
    """Reject invalid row bounds before starting kubectl."""

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No transport call is permitted")

    with pytest.raises(ValueError, match="1 through 1000"):
        query.query_audit("archive", namespace="ihv-cenic", since="", limit=limit, run=fail)


@pytest.mark.parametrize("limit", ["0", "1001", "01", "١", "10000", "-1", "abc"])
def test_cli_preserves_ascii_limit_validation(
    limit: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep the original limit grammar and CLI exit status before any transport."""

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No transport call is permitted")

    monkeypatch.setattr(query, "query_audit", fail)
    with pytest.raises(SystemExit) as error:
        query.main(["--limit", limit], environ={})
    assert error.value.code == 2
    assert "--limit must be an integer from 1 through 1000" in capsys.readouterr().err


@pytest.mark.parametrize("override", [None, "pod/retained-map"])
def test_cli_defaults_and_flag_overrides(
    override: str | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Retain environment precedence while selecting the active archive by default."""

    calls = []

    def read(source: str, **options: Any) -> str:
        calls.append((source, options))
        return '{"deliveryId":"one"}\n'

    monkeypatch.setattr(query, "query_audit", read)
    values = {
        "IHV_ALERT_AUDIT_NAMESPACE": "alternate",
        "IHV_ALERT_AUDIT_SINCE": "2026-09-01",
        "IHV_ALERT_AUDIT_LIMIT": "70",
    }
    if override is not None:
        values["IHV_ALERT_AUDIT_POSTGRES_RESOURCE"] = override
    assert query.main(["--since", "2026-10-01", "--limit", "2"], environ=values) == 0
    assert calls == [
        (
            "legacy" if override else "archive",
            {
                "namespace": "alternate",
                "since": "2026-10-01",
                "limit": 2,
                "legacy_resource": override,
            },
        )
    ]
    assert json.loads(capsys.readouterr().out)["deliveryId"] == "one"


def test_explicit_source_selects_history_and_empty_defaults_fall_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Honor explicit history selection and the original empty-environment defaults."""

    calls = []

    def read(source: str, **options: Any) -> str:
        calls.append((source, options))
        return ""

    monkeypatch.setattr(query, "query_audit", read)
    assert (
        query.main(
            ["--source", "map-history"],
            environ={
                key: ""
                for key in [
                    "IHV_ALERT_AUDIT_NAMESPACE",
                    "IHV_ALERT_AUDIT_SINCE",
                    "IHV_ALERT_AUDIT_LIMIT",
                ]
            },
        )
        == 0
    )
    assert calls == [
        (
            "map-history",
            {
                "namespace": "ihv-cenic",
                "since": "1970-01-01T00:00:00Z",
                "limit": 100,
                "legacy_resource": None,
            },
        )
    ]


@pytest.mark.parametrize(
    ("source", "legacy_resource"),
    [
        ("legacy", None),
        ("archive", "pod/legacy"),
        ("map-history", "pod/legacy"),
        ("bad", None),
    ],
)
def test_invalid_source_configuration_prevents_transport(
    source: str,
    legacy_resource: str | None,
) -> None:
    """Reject ambiguous resource selection before querying any database."""

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No transport call is permitted")

    with pytest.raises(ValueError):
        query.query_audit(
            source,
            namespace="ihv-cenic",
            since="",
            limit=1,
            legacy_resource=legacy_resource,
            run=fail,
        )


@dataclass
class Database:
    """Record connection policy and parameterized SQL at the remote adapter seam."""

    superuser: str = "off"
    error: bool = False
    actions: list[Any] = field(default_factory=list)
    closed: bool = False

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *args: Any) -> None:
        pass

    def set_session(self, **options: Any) -> None:
        self.actions.append(("session", options))

    def cursor(self) -> Database:
        return self

    def execute(self, sql: str, params: Any = None) -> None:
        self.actions.append(("execute", sql, params))
        if params is not None and self.error:
            raise RuntimeError("SQL timeout")

    def fetchone(self) -> tuple[str]:
        return (self.superuser,)

    def fetchall(self) -> list[tuple[str]]:
        return [(json.dumps({"deliveryId": "one", "smtpAcceptedAt": None}),)]

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize("prefix", ["SENSOR_INGESTION_POSTGRES", "FIELD_CAPTURE_POSTGRES"])
def test_remote_adapter_uses_readonly_application_session(
    prefix: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run the exact shipped program with existing settings and a recording database."""

    database = Database(superuser="on" if prefix == "FIELD_CAPTURE_POSTGRES" else "off")
    calls = []
    for key, value in {
        "HOST": "database-host",
        "PORT": "5432",
        "DATABASE": "audit",
        "USER": "reader",
        "PASSWORD": "private-password-marker",
    }.items():
        monkeypatch.setenv(prefix + "_" + key, value)
    monkeypatch.setenv("PGSSLMODE", "verify-full")
    monkeypatch.setenv("PGSSLROOTCERT", "/ca/tls.crt")
    monkeypatch.setattr(sys, "argv", ["-", prefix, "2026-10-01", "7", query.AUDIT_SQL])

    def connect(settings: Any, **options: Any) -> Database:
        calls.append((settings, options))
        return database

    monkeypatch.setattr(postgres_runtime, "open_postgres_connection", connect)
    exec(query.REMOTE_PROGRAM, {})
    settings, options = calls[0]
    assert settings.user == "reader"
    assert settings.password == "private-password-marker"
    assert options == {
        "application_name": "ihv-audit-history-query",
        "connect_timeout": 5,
        "statement_timeout_ms": 20000,
        "lock_timeout_ms": 5000,
    }
    expected = [("session", {"readonly": True})]
    if prefix == "SENSOR_INGESTION_POSTGRES":
        expected.append(("execute", "SHOW is_superuser", None))
    expected.append(
        ("execute", query.AUDIT_SQL, {"audit_since": "2026-10-01", "audit_limit": 7})
    )
    assert database.actions == expected
    assert json.loads(capsys.readouterr().out)["smtpAcceptedAt"] is None
    assert database.closed


@pytest.mark.parametrize("failure", ["tls", "superuser", "sql"])
def test_remote_failure_has_no_rows_and_releases_connection(
    failure: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fail closed for unverified TLS, privileged roles, and server query errors."""

    prefix = "SENSOR_INGESTION_POSTGRES"
    for key in ["HOST", "DATABASE", "USER", "PASSWORD"]:
        monkeypatch.setenv(prefix + "_" + key, "value")
    monkeypatch.setenv("PGSSLMODE", "disable" if failure == "tls" else "verify-full")
    monkeypatch.setenv("PGSSLROOTCERT", "/ca/tls.crt")
    monkeypatch.setattr(sys, "argv", ["-", prefix, "2026-10-01", "7", query.AUDIT_SQL])
    database = Database(
        superuser="on" if failure == "superuser" else "off", error=failure == "sql"
    )
    connected = []

    def connect(*args: Any, **kwargs: Any) -> Database:
        connected.append(True)
        return database

    monkeypatch.setattr(postgres_runtime, "open_postgres_connection", connect)
    with pytest.raises(RuntimeError):
        exec(query.REMOTE_PROGRAM, {})
    assert not capsys.readouterr().out
    assert bool(connected) == (failure != "tls")
    assert database.closed == (failure != "tls")


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(
            1, ["kubectl"], output='{"deliveryId":"partial"}\n', stderr="query canceled"
        ),
        subprocess.TimeoutExpired(["kubectl"], 35, output='{"deliveryId":"partial"}\n'),
        ValueError("The audit query returned invalid JSON Lines."),
    ],
)
def test_cli_failure_does_not_publish_partial_history(
    failure: Exception,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return failure without publishing rows from a canceled or invalid read."""

    def read(*args: Any, **kwargs: Any) -> str:
        raise failure

    monkeypatch.setattr(query, "query_audit", read)
    assert query.main([], environ={}) == 1
    output = capsys.readouterr()
    assert not output.out
    assert output.err
    assert "partial" not in output.err
