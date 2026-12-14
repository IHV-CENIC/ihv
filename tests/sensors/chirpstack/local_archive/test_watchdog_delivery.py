"""Contracts for the per-sink delivery checks of the Mac archive watchdog."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from k8s.monitoring import monitor_checks
from sensors.chirpstack.local_archive import watchdog_delivery_checks
from sensors.chirpstack.local_archive.schema import SINKS
from tests.support.chirpstack_watchdog_test_support import StaticRunner, watchdog_config

Observation = dict[str, int | str | None]


def _delivery(**overrides: int | str | None) -> Observation:
    """Build one healthy sink observation, with overrides for the field under test."""

    values: Observation = {
        "failing_rows": 0,
        "overdue_rows": 0,
        "successes": 84,
        "failures": 0,
        "last_error": None,
    }
    values.update(overrides)
    return values


def _checks(tmp_path: Path, output: object) -> list[monitor_checks.CheckResult]:
    """Run the query through a fixed runner, and evaluate every sink."""

    runner = StaticRunner(json.dumps(output))
    snapshot = watchdog_delivery_checks.delivery_snapshot(watchdog_config(tmp_path), runner)
    return watchdog_delivery_checks.delivery_checks(snapshot)


def _thingsboard(tmp_path: Path, **overrides: int | str | None) -> monitor_checks.CheckResult:
    """Evaluate the ThingsBoard sink, with the other sinks healthy."""

    observed = {sink: _delivery() for sink in SINKS}
    observed["thingsboard"] = _delivery(**overrides)
    return _checks(tmp_path, observed)[SINKS.index("thingsboard")]


@pytest.mark.parametrize(
    ("case", "overrides", "ok"),
    [
        ("healthy", {}, True),
        # No uplink arrived in the window, so nothing is due and nothing succeeds.
        ("quiet", {"successes": 0}, True),
        # A drain after a stopped replay: due rows wait, but the sink keeps delivering.
        ("draining", {"overdue_rows": 9047, "successes": 494, "failures": 1}, True),
        # December 12: rows that ThingsBoard refused stayed undelivered for 40 hours.
        ("refused rows", {"failing_rows": 145, "overdue_rows": 13254, "successes": 0}, False),
        ("one refused row", {"failing_rows": 1, "successes": 300}, False),
        # The replay stopped: rows wait, and the sink has no success.
        ("stalled", {"overdue_rows": 3, "successes": 0}, False),
    ],
)
def test_sink_fails_on_refused_or_stalled_delivery(
    tmp_path: Path, case: str, overrides: Observation, ok: bool
) -> None:
    """Fail on rows that stay refused, or on due rows while the sink delivers nothing."""

    assert _thingsboard(tmp_path, **overrides).ok is ok, case


def test_summary_names_the_counts_and_the_newest_error(tmp_path: Path) -> None:
    """The summary carries the counts and the newest error, so the alert names the cause."""

    error = "RuntimeError: ThingsBoard accepted telemetry but source values are not stored"
    check = _thingsboard(
        tmp_path,
        failing_rows=145,
        overdue_rows=13254,
        successes=0,
        failures=26,
        last_error=error,
    )

    assert check.summary == (
        "thingsboard over 15 min: failing_rows=145, overdue_rows=13254, successes=0, "
        f"failures=26. Last error: {error}"
    )
    assert check.details["failing_rows"] == 145
    assert check.details["window_seconds"] == 900


def test_longest_summary_fits_the_heartbeat_limit(tmp_path: Path) -> None:
    """The heartbeat keeps summaries up to 300 characters, so the longest one must fit."""

    worst = _delivery(
        failing_rows=9_999_999,
        overdue_rows=9_999_999,
        successes=9_999_999,
        failures=9_999_999,
        last_error="x" * watchdog_delivery_checks.ERROR_CHARACTERS,
    )
    checks = _checks(tmp_path, {sink: worst for sink in SINKS})

    assert max(len(check.summary) for check in checks) <= 300


def test_each_sink_gets_its_own_check_in_schema_order(tmp_path: Path) -> None:
    """One check for each delivery sink, named for the sink, from one archive query."""

    runner = StaticRunner(json.dumps({sink: _delivery() for sink in SINKS}))
    snapshot = watchdog_delivery_checks.delivery_snapshot(watchdog_config(tmp_path), runner)

    assert [check.name for check in watchdog_delivery_checks.delivery_checks(snapshot)] == [
        "delivery-thingsboard",
        "delivery-influxdb",
        "delivery-postgres-http",
    ]
    (command,) = runner.commands
    assert command[-1] == watchdog_delivery_checks.DELIVERY_SNAPSHOT_SQL
    assert "--dbname chirpstack_integration" in " ".join(command)
    assert all(f"'{sink}'" in command[-1] for sink in SINKS)


@pytest.mark.parametrize(
    "output",
    [
        {"thingsboard": _delivery(), "influxdb": _delivery()},
        {**{sink: _delivery() for sink in SINKS}, "mqtt": _delivery()},
        {sink: _delivery(successes="84") for sink in SINKS},
        {sink: [] for sink in SINKS},
        [],
    ],
)
def test_snapshot_rejects_a_changed_result(tmp_path: Path, output: object) -> None:
    """A changed query result fails the run, so the stale heartbeat alerts."""

    with pytest.raises(RuntimeError):
        _checks(tmp_path, output)
