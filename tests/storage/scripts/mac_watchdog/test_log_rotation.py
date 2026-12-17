"""Tests for the monthly rotation of the Mac Studio LaunchAgent logs."""

from __future__ import annotations

from datetime import date, datetime, timezone
import gzip
from pathlib import Path

import pytest

from storage.scripts.mac_watchdog import log_rotation

DECEMBER_FIRST = datetime(2026, 12, 1, 0, 0, 30, tzinfo=timezone.utc)


def write_log(folder: Path, started: str | None, text: str = "record\n") -> Path:
    """Write a watchdog log, and its start date when one is given."""
    log = folder / "chirpstack-archive-watchdog.log"
    log.write_text(text)
    if started is not None:
        (folder / "chirpstack-archive-watchdog.log.started").write_text(f"{started}\n")
    return log


def test_a_log_that_began_this_month_stays(tmp_path):
    """Leave a log in place when it began in the current month."""
    log = write_log(tmp_path, "2026-12-01")

    assert log_rotation.rotate_monthly(log, now=DECEMBER_FIRST) is None

    assert log.read_text() == "record\n"
    assert not (tmp_path / "archive").exists()


def test_a_log_from_an_earlier_month_moves_to_the_archive(tmp_path):
    """Move last month's log to the archive under its dates, and start a new month."""
    log = write_log(tmp_path, "2026-11-03", "november\n")

    moved = log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)

    name = "chirpstack-archive-watchdog.2026-11-03_to_2026-12-01.log"
    assert moved == tmp_path / "archive" / name
    assert moved.read_text() == "november\n"
    assert not log.exists()
    assert (tmp_path / "chirpstack-archive-watchdog.log.started").read_text() == "2026-12-01\n"


def test_the_next_run_compresses_the_moved_log_and_keeps_every_month(tmp_path):
    """Compress a log that an earlier run moved, and delete no archived month."""
    archive = tmp_path / "archive"
    archive.mkdir()
    older = archive / "chirpstack-archive-watchdog.2026-10-01_to_2026-11-01.log.gz"
    older.write_bytes(gzip.compress(b"october\n"))
    log = write_log(tmp_path, "2026-11-01", "november\n")
    moved = log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)
    log = write_log(tmp_path, None, "december\n")

    assert log_rotation.rotate_monthly(log, now=DECEMBER_FIRST) is None

    assert not moved.exists()
    assert gzip.decompress(moved.with_name(moved.name + ".gz").read_bytes()) == b"november\n"
    assert gzip.decompress(older.read_bytes()) == b"october\n"
    assert log.read_text() == "december\n"


def test_compression_leaves_the_other_agent_logs_alone(tmp_path):
    """Compress only this log's months, because another agent may still write its moved log."""
    archive = tmp_path / "archive"
    archive.mkdir()
    other = archive / "nextcloud-temp-audit.2026-11-01_to_2026-12-01.log"
    other.write_text("audit\n")
    log = write_log(tmp_path, "2026-12-01")

    log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)

    assert other.read_text() == "audit\n"


@pytest.mark.parametrize(
    ("created", "expected"),
    [
        (date(2026, 9, 12), "chirpstack-archive-watchdog.2026-09-12_to_2026-12-01.log"),
        (None, "chirpstack-archive-watchdog.unknown_to_2026-12-01.log"),
    ],
)
def test_a_log_without_a_start_date_uses_its_creation_date(
    tmp_path, monkeypatch, created, expected
):
    """Date a log from before the rotation by its creation time, where the system has one."""
    monkeypatch.setattr(log_rotation, "_creation_date", lambda path: created)
    log = write_log(tmp_path, None)

    moved = log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)

    assert moved == tmp_path / "archive" / expected


def test_a_log_created_this_month_gets_its_start_date(tmp_path, monkeypatch):
    """Record the start date of a new log that launchd created this month."""
    monkeypatch.setattr(log_rotation, "_creation_date", lambda path: date(2026, 12, 1))
    log = write_log(tmp_path, None)

    assert log_rotation.rotate_monthly(log, now=DECEMBER_FIRST) is None

    assert log.exists()
    assert (tmp_path / "chirpstack-archive-watchdog.log.started").read_text() == "2026-12-01\n"


def test_a_damaged_start_date_falls_back_to_the_creation_date(tmp_path, monkeypatch):
    """Rotate by the creation date when the start-date file cannot be read as a date."""
    monkeypatch.setattr(log_rotation, "_creation_date", lambda path: date(2026, 10, 2))
    log = write_log(tmp_path, "not a date")

    moved = log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)

    assert moved.name == "chirpstack-archive-watchdog.2026-10-02_to_2026-12-01.log"
    assert (tmp_path / "chirpstack-archive-watchdog.log.started").read_text() == "2026-12-01\n"


def test_a_second_move_on_the_same_day_keeps_the_first(tmp_path):
    """Give a moved log a new name when the archive already has that name."""
    archive = tmp_path / "archive"
    archive.mkdir()
    first = archive / "chirpstack-archive-watchdog.2026-11-03_to_2026-12-01.log.gz"
    first.write_bytes(gzip.compress(b"first\n"))
    log = write_log(tmp_path, "2026-11-03", "second\n")

    moved = log_rotation.rotate_monthly(log, now=DECEMBER_FIRST)

    assert moved.name == "chirpstack-archive-watchdog.2026-11-03_to_2026-12-01-1.log"
    assert gzip.decompress(first.read_bytes()) == b"first\n"


def test_cli_rotates_the_named_log(tmp_path, capsys):
    """Rotate the log named on the command line, and print where it went."""
    log = write_log(tmp_path, "2020-01-01")

    assert log_rotation.main([str(log)]) == 0

    assert "chirpstack-archive-watchdog.2020-01-01_to_" in capsys.readouterr().out
    assert not log.exists()
