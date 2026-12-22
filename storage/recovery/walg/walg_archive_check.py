"""Check one WAL-G archive and the replication slot that feeds it.

The check CronJob runs this module in the ``ihv-wal-g`` image, next to ``wal-g`` and ``psql``.
It reads the receiver's environment: the libpq ``PG*`` settings, ``WALG_SLOTNAME``, and the
WAL-G storage settings. It runs three checks:

1. ``slot``: the slot exists on the primary, a receiver holds it, and its ``wal_status`` is
   ``reserved``. A lost slot stops the archive until we drop it and take a new base backup.
2. ``backup``: the newest base backup finished less than ``WALG_CHECK_MAX_BACKUP_AGE_HOURS``
   ago.
3. ``wal-verify``: ``wal-g wal-verify`` from that backup finds no lost segment, and the newest
   archived timeline is the cluster's timeline. ``wal-verify`` exits 0 even when it reports
   ``FAILURE``, so the check reads its JSON report. A full check from the oldest backup would
   report a gap that a new backup has already closed.

The run prints one JSON line for each check and exits 1 when any check fails.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
import os
import subprocess
import sys

# Answer one command: its arguments and its standard input give its standard output.
Runner = Callable[[Sequence[str], str | None], str]

# psql substitutes :'slot' as a quoted literal only in input it reads, not in -c text.
SLOT_QUERY = (
    "SELECT active, coalesce(wal_status, '') FROM pg_catalog.pg_replication_slots"
    " WHERE slot_name = :'slot'\n"
)
DEFAULT_MAX_BACKUP_AGE_HOURS = 26.0
# The Job deadline must leave room for all three commands.
COMMAND_TIMEOUT_SECONDS = 240
_STDERR_TAIL = 400


class CheckError(RuntimeError):
    """A check command failed or returned output that the check cannot read."""


@dataclass(frozen=True)
class Result:
    """The outcome of one check.

    Attributes:
        check: Check name: ``slot``, ``backup``, or ``wal-verify``.
        ok: Whether the check passed.
        detail: What the check found, for the log line.
    """

    check: str
    ok: bool
    detail: str

    def line(self) -> str:
        """Return the result as one JSON log line."""
        return json.dumps({"check": self.check, "ok": self.ok, "detail": self.detail})


def run_command(command: Sequence[str], stdin: str | None) -> str:
    """Run ``command`` and return its standard output.

    Raises:
        CheckError: The command exited nonzero. The message ends with its standard error.
    """
    completed = subprocess.run(
        list(command),
        input=stdin,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0:
        stderr = completed.stderr.strip()[-_STDERR_TAIL:]
        raise CheckError(f"{command[0]} {command[1]} exited {completed.returncode}: {stderr}")
    return completed.stdout


def check_slot(slot: str, run: Runner) -> Result:
    """Check that a receiver holds ``slot`` on the primary and that its WAL is reserved."""
    command = ["psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-v", f"slot={slot}"]
    row = run(command, SLOT_QUERY).strip()
    if not row:
        return Result("slot", False, f"slot {slot} does not exist on the primary")
    active, _, wal_status = row.partition("|")
    ok = active == "t" and wal_status == "reserved"
    return Result("slot", ok, f"slot {slot} active={active} wal_status={wal_status}")


def newest_backup(listing: str) -> tuple[str, datetime] | None:
    """Return the name and finish time of the newest backup in ``backup-list --json`` output.

    ``backup-list`` prints nothing on standard output when the archive holds no backup.
    """
    if not listing.strip():
        return None
    backups = [
        (datetime.fromisoformat(entry["time"]), entry["backup_name"])
        for entry in json.loads(listing)
    ]
    if not backups:
        return None
    finished, name = max(backups)
    return name, finished


def check_backup(run: Runner, now: datetime, max_age: timedelta) -> tuple[Result, str | None]:
    """Check the age of the newest base backup, and return its name for ``wal-verify``."""
    found = newest_backup(run(["wal-g", "backup-list", "--json"], None))
    if found is None:
        return Result("backup", False, "the archive holds no base backup"), None
    name, finished = found
    age = now - finished
    detail = f"newest {name} finished {finished.isoformat()} age {int(age.total_seconds())} s"
    return Result("backup", age <= max_age, detail), name


def check_verify(backup: str, run: Runner) -> Result:
    """Check the WAL from ``backup`` on with ``wal-verify``, and name each range not found."""
    command = [
        "wal-g",
        "wal-verify",
        "integrity",
        "timeline",
        "--json",
        "--backup-name",
        backup,
    ]
    report = json.loads(run(command, None))
    integrity = report["integrity"]["status"]
    timeline = report["timeline"]["status"]
    gaps = [
        f"{entry['status']} {entry['start_segment']}..{entry['end_segment']}"
        for entry in report["integrity"]["details"]
        if entry["status"] != "FOUND"
    ]
    detail = f"integrity {integrity} timeline {timeline} from {backup}"
    if gaps:
        detail += ": " + ", ".join(gaps)
    return Result("wal-verify", integrity != "FAILURE" and timeline == "OK", detail)


def _guarded(name: str, check: Callable[[], Result]) -> Result:
    """Run one check, and turn a command or output error into a failed result."""
    try:
        return check()
    except (CheckError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as error:
        return Result(name, False, f"{type(error).__name__}: {error}")


def run_checks(env: Mapping[str, str], run: Runner, now: datetime) -> list[Result]:
    """Run the slot, backup, and verify checks, and return their results in that order."""
    slot = env["WALG_SLOTNAME"]
    hours = float(env.get("WALG_CHECK_MAX_BACKUP_AGE_HOURS", DEFAULT_MAX_BACKUP_AGE_HOURS))
    results = [_guarded("slot", lambda: check_slot(slot, run))]
    newest: list[str] = []

    def backup() -> Result:
        result, name = check_backup(run, now, timedelta(hours=hours))
        if name is not None:
            newest.append(name)
        return result

    results.append(_guarded("backup", backup))
    if newest:
        results.append(_guarded("wal-verify", lambda: check_verify(newest[0], run)))
    return results


def _now() -> datetime:
    return datetime.now(UTC)


def main(argv: Sequence[str] | None = None) -> int:
    """Print one JSON line for each check, and return 1 when any check fails."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    results = run_checks(os.environ, run_command, _now())
    for result in results:
        print(result.line(), flush=True)
    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
