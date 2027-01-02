"""Behavior of the WAL-G archive check that the archiver CronJobs run."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import json
import subprocess

import pytest

from storage.recovery.walg import walg_archive_check as check
from storage.recovery.walg.walg_command import STDERR_TAIL

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ENV = {"WALG_SLOTNAME": "ihv_walg_archive", "WALG_CHECK_MAX_BACKUP_AGE_HOURS": "26"}


def _listing(*backups: tuple[str, str]) -> str:
    return json.dumps(
        [
            {"backup_name": name, "time": time, "wal_file_name": name[5:]}
            for name, time in backups
        ]
    )


def _verify(integrity: str, timeline: str = "OK", missing: str = "") -> str:
    details = [
        {
            "timeline_id": 3,
            "start_segment": "00000003000000000000003D",
            "end_segment": "00000003000000000000003E",
            "segments_count": 2,
            "status": "FOUND",
        }
    ]
    if missing:
        details.append(
            {
                "timeline_id": 3,
                "start_segment": "00000003000000000000003F",
                "end_segment": "000000030000000000000041",
                "segments_count": 3,
                "status": missing,
            }
        )
    return json.dumps(
        {
            "integrity": {"status": integrity, "details": details},
            "timeline": {"status": timeline, "details": {"current_timeline_id": 3}},
        }
    )


class FakeRunner:
    """Answer each command from a table keyed by its first two words, and record the calls."""

    def __init__(self, answers: dict[tuple[str, str], str | Exception]) -> None:
        self.answers = answers
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(self, command: Sequence[str], stdin: str | None) -> str:
        self.calls.append((list(command), stdin))
        answer = self.answers[(command[0], command[1])]
        if isinstance(answer, Exception):
            raise answer
        return answer


_TWO_BACKUPS = _listing(
    # Listed oldest last, so the check must pick the newest by time, not by position.
    ("base_00000003000000000000003D", "2026-12-22T01:48:46.684Z"),
    ("base_000000030000000000000007", "2026-12-21T01:11:18.993Z"),
)


def _healthy(
    slot: str | Exception = "t|reserved\n",
    backups: str | Exception = _TWO_BACKUPS,
    verify: str | Exception = "",
) -> FakeRunner:
    return FakeRunner(
        {
            ("psql", "-XAt"): slot,
            ("wal-g", "backup-list"): backups,
            ("wal-g", "wal-verify"): verify or _verify("OK"),
        }
    )


def _by_check(results: list[check.Result]) -> dict[str, check.Result]:
    return {result.check: result for result in results}


def test_a_healthy_archive_passes_every_check_and_verifies_from_the_newest_backup() -> None:
    """Pass the slot, backup, and verify checks, and verify from the newest backup by time."""
    runner = _healthy()

    results = _by_check(check.run_checks(ENV, runner, NOW))

    assert all(result.ok for result in results.values()), results
    assert list(results) == ["slot", "backup", "wal-verify"]
    verify_command = next(command for command, _ in runner.calls if command[1] == "wal-verify")
    assert verify_command[-2:] == ["--backup-name", "base_00000003000000000000003D"]
    assert "--json" in verify_command


def test_the_slot_query_names_the_slot_through_a_psql_variable() -> None:
    """Pass the slot name as a psql variable and send the query on standard input."""
    runner = _healthy()

    check.run_checks(ENV, runner, NOW)

    command, stdin = next(call for call in runner.calls if call[0][0] == "psql")
    assert "slot=ihv_walg_archive" in command
    assert "ON_ERROR_STOP=1" in command
    assert stdin is not None and ":'slot'" in stdin
    assert "ihv_walg_archive" not in stdin


@pytest.mark.parametrize(
    ("answer", "detail"),
    [
        ("", "does not exist"),
        ("f|reserved\n", "active=f"),
        ("t|extended\n", "wal_status=extended"),
        ("f|lost\n", "wal_status=lost"),
    ],
)
def test_a_missing_idle_or_unreserved_slot_fails(answer: str, detail: str) -> None:
    """Fail the slot check unless a receiver holds the slot and its WAL is reserved."""
    results = _by_check(check.run_checks(ENV, _healthy(slot=answer), NOW))

    assert not results["slot"].ok
    assert detail in results["slot"].detail


def test_an_archive_without_a_base_backup_fails_and_skips_verify() -> None:
    """Fail when the archive holds no base backup, and run no verify without one."""
    runner = _healthy(backups="")

    results = _by_check(check.run_checks(ENV, runner, NOW))

    assert not results["backup"].ok
    assert "no base backup" in results["backup"].detail
    assert "wal-verify" not in results
    assert all(command[1] != "wal-verify" for command, _ in runner.calls)


def test_an_old_newest_backup_fails_and_still_verifies() -> None:
    """Fail when the newest backup is older than the limit, and still verify the WAL after."""
    old = _listing(("base_000000030000000000000007", "2026-12-21T09:59:00Z"))

    results = _by_check(check.run_checks(ENV, _healthy(backups=old), NOW))

    assert not results["backup"].ok
    assert "age 93660 s" in results["backup"].detail
    assert results["wal-verify"].ok


def test_a_lost_segment_fails_verify_and_names_the_range() -> None:
    """Fail on an integrity FAILURE, which wal-verify reports with exit code 0."""
    report = _verify("FAILURE", missing="MISSING_LOST")

    results = _by_check(check.run_checks(ENV, _healthy(verify=report), NOW))

    assert not results["wal-verify"].ok
    assert "MISSING_LOST 00000003000000000000003F..000000030000000000000041" in (
        results["wal-verify"].detail
    )


def test_segments_still_uploading_pass_with_their_range() -> None:
    """Pass an integrity WARNING, which names segments that are still on their way."""
    report = _verify("WARNING", missing="MISSING_UPLOADING")

    results = _by_check(check.run_checks(ENV, _healthy(verify=report), NOW))

    assert results["wal-verify"].ok
    assert "MISSING_UPLOADING" in results["wal-verify"].detail


def test_a_timeline_mismatch_fails_verify() -> None:
    """Fail when the archive's newest timeline is not the cluster's timeline."""
    report = _verify("OK", timeline="FAILURE")

    results = _by_check(check.run_checks(ENV, _healthy(verify=report), NOW))

    assert not results["wal-verify"].ok


def test_a_failed_command_fails_only_its_own_check() -> None:
    """Report a command error as a failed check and keep running the other checks."""
    error = check.CheckError("psql exited 2: connection refused")

    results = _by_check(check.run_checks(ENV, _healthy(slot=error), NOW))

    assert not results["slot"].ok
    assert "connection refused" in results["slot"].detail
    assert results["backup"].ok
    assert results["wal-verify"].ok


def test_run_command_raises_with_the_end_of_standard_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Raise a CheckError that names the command and its exit code on a nonzero exit."""

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            ["wal-g"], 1, stdout="", stderr="x" * 2 * STDERR_TAIL + "bad"
        )

    monkeypatch.setattr(check.subprocess, "run", fake_run)

    with pytest.raises(
        check.CheckError, match=r"wal-g backup-list exited 1: x+bad$"
    ) as raised:
        check.run_command(["wal-g", "backup-list", "--json"], None)
    assert len(str(raised.value)) < STDERR_TAIL + 100


def test_run_command_keeps_the_first_connection_error_of_wal_g(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the PGHOST error that wal-g logs before it falls back to localhost.

    On January 2 the check kept only the last 400 characters, which began inside the fallback
    line, so the log did not show why the connection to PGHOST failed.
    """
    stderr = (
        "INFO: 2027/01/02 01:26:31.900000 Selected backup base_000000530000003C00000098\n"
        "ERROR: 2027/01/02 01:26:32.600000 failed to connect to"
        " `user=standby database=postgres`:\n"
        "\tdb.example.svc.cluster.local:5432: hostname resolving error: lookup"
        " db.example.svc.cluster.local: no such host\n"
        "ERROR: 2027/01/02 01:26:32.600100 Failed to connect using provided PGHOST"
        " and PGPORT, trying localhost:5432\n"
        "ERROR: 2027/01/02 01:26:32.646388 Failed to establish a connection to"
        " Postgres cluster Connect: postgres connection failed: failed to connect to"
        " `user=standby database=postgres`:\n"
        "\t127.0.0.1:5432 (localhost): dial error: dial tcp 127.0.0.1:5432:"
        " connect: connection refused\n"
        "\t[::1]:5432 (localhost): dial error: dial tcp [::1]:5432:"
        " connect: connection refused"
    )

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(["wal-g"], 1, stdout="", stderr=stderr)

    monkeypatch.setattr(check.subprocess, "run", fake_run)

    with pytest.raises(check.CheckError) as raised:
        check.run_command(["wal-g", "wal-verify", "integrity"], None)
    assert "lookup db.example.svc.cluster.local: no such host" in str(raised.value)
    assert str(raised.value).endswith("connect: connection refused")


def test_main_prints_one_json_line_per_check_and_sets_the_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Print one JSON line for each check, and exit 1 when any check fails."""
    monkeypatch.setattr(check, "run_command", _healthy(slot="f|reserved\n"))
    monkeypatch.setattr(check, "_now", lambda: NOW)
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)

    code = check.main([])

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert code == 1
    assert [line["check"] for line in lines] == ["slot", "backup", "wal-verify"]
    assert [line["ok"] for line in lines] == [False, True, True]
