"""Check the one ThingsBoard database setting of the two replay commands."""

from __future__ import annotations

import sys
from typing import Any

import pytest

from sensors.replay import thingsboard_database
from sensors.replay.dragino_numeric import rebuild_history
from sensors.replay.fleet import backfill_thingsboard
from sensors.replay.thingsboard_database import DEFAULT_HOST, ThingsBoardDatabase


def test_connect_passes_the_location_password_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Open the named database with a 20-second connect limit."""

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        thingsboard_database.psycopg2, "connect", lambda **kwargs: calls.append(kwargs)
    )

    ThingsBoardDatabase("db", 6543, "tb", "reader").connect("secret")

    assert calls == [
        {
            "host": "db",
            "port": 6543,
            "dbname": "tb",
            "user": "reader",
            "password": "secret",
            "connect_timeout": 20,
        }
    ]


@pytest.mark.parametrize(
    "module,work,extra_arguments",
    [
        (
            backfill_thingsboard,
            "_execute_fleet_backfill",
            ["--end", "2026-08-01T00:00:00Z"],
        ),
        (
            rebuild_history,
            "materialize_numeric_history",
            ["--end", "2026-08-01T00:00:00Z", "--output", "out.gz", "--report", "r.json"],
        ),
    ],
)
@pytest.mark.parametrize(
    "options,expected,password_env",
    [
        (
            [],
            ThingsBoardDatabase(DEFAULT_HOST, 5432, "thingsboard", "thingsboard"),
            "TB_PG_PASSWORD",
        ),
        (
            ["--tb-host", "h", "--tb-port", "6543", "--tb-db", "d", "--tb-user", "u"]
            + ["--tb-password-env", "OTHER_PASSWORD"],
            ThingsBoardDatabase("h", 6543, "d", "u"),
            "OTHER_PASSWORD",
        ),
    ],
)
def test_both_replay_commands_read_the_same_database_options(
    monkeypatch: pytest.MonkeyPatch,
    module: Any,
    work: str,
    extra_arguments: list[str],
    options: list[str],
    expected: ThingsBoardDatabase,
    password_env: str,
) -> None:
    """Give each command the read-replica defaults and the same five overrides."""

    calls: list[tuple[ThingsBoardDatabase, str]] = []

    def record(settings: Any, token: str, password: str) -> dict[str, str]:
        assert token == "influx-token"
        calls.append((settings.thingsboard, password))
        return {}

    monkeypatch.setattr(module, "require_incluster_runtime", lambda _name: None)
    monkeypatch.setattr(module, work, record)
    report_writer = (
        "_emit_json_report" if hasattr(module, "_emit_json_report") else "emit_json_report"
    )
    monkeypatch.setattr(module, report_writer, lambda *_args, **_kwargs: None)
    monkeypatch.setenv("INFLUXDB_TOKEN", "influx-token")
    monkeypatch.setenv(password_env, "tb-password")
    monkeypatch.setattr(sys, "argv", ["replay", *extra_arguments, *options])

    assert module.main() == 0
    assert calls == [(expected, "tb-password")]
