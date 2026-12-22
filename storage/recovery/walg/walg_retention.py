"""Keep one WAL-G archive by our retention policy: check a restore, then purge.

We keep at least ``WALG_RETAIN_DAYS`` days of base backups and WAL, and each month we restore
the backups before older ones go. The monthly retention CronJob of each archive runs three
steps in one Pod, in this order:

1. ``plan`` lists the base backups and picks the boundary: the newest backup that finished at
   least ``WALG_RETAIN_DAYS`` days ago. That backup and the WAL after it restore every point of
   the retention window, so every older backup and WAL segment can go. Before any backup is
   that old, there is no boundary, the oldest backup gets the restore check, and nothing goes.
   The step writes the plan, the name of the backup to restore, and a copy of ``wal-g`` and
   ``restore_check.sh`` for a restore step in another image.
2. ``restore_check.sh`` restores that backup in a scratch volume, replays every archived WAL
   segment after it, and writes what the restored server shows.
3. ``purge`` deletes the backups and WAL older than the boundary with
   ``wal-g delete before``. It refuses unless the restore checked the boundary, the replay
   passed the stop point of the newest backup of the plan, the boundary is still listed, and
   at least ``WALG_RETAIN_MIN_BACKUPS`` backups remain from the boundary on.

Each step prints JSON lines. A step that refuses or fails exits 1, so the Job fails and pages
through ``IHVCronJobRunFailed``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

# Answer one command: its arguments give its standard output.
Runner = Callable[[Sequence[str]], str]

DEFAULT_RETAIN_DAYS = 30
DEFAULT_MIN_BACKUPS = 4
# A listing is quick. A delete of a month of WAL removes thousands of objects.
LIST_TIMEOUT_SECONDS = 300
DELETE_TIMEOUT_SECONDS = 3600
RESTORE_SCRIPT = Path(__file__).with_name("restore_check.sh")
_STDERR_TAIL = 400


class RetentionError(RuntimeError):
    """A command failed, or a guard refused the purge."""


@dataclass(frozen=True, order=True)
class Backup:
    """One base backup in ``wal-g backup-list --detail --json`` output.

    Attributes:
        finished: When the backup finished.
        name: The backup name, such as ``base_000000010000000000000023``.
        finish_lsn: The WAL position where the backup stopped.
    """

    finished: datetime
    name: str
    finish_lsn: int


@dataclass(frozen=True)
class Plan:
    """The restore check and the purge that one retention run makes.

    Attributes:
        check: The backup to restore: the boundary, or the oldest backup without one.
        boundary: The newest backup that finished before the cutoff. Every older backup and WAL
            segment can go. ``None`` when no backup is that old yet.
        cutoff: The start of the retention window, ISO 8601.
        newest: The newest backup. The replay must pass its stop point.
        newest_finish_lsn: The stop point of the newest backup.
        kept: How many backups the archive keeps from ``check`` on.
        older: The backups older than the boundary, oldest first.
    """

    check: str
    boundary: str | None
    cutoff: str
    newest: str
    newest_finish_lsn: int
    kept: int
    older: list[str]


def run_command(command: Sequence[str], timeout: int = LIST_TIMEOUT_SECONDS) -> str:
    """Run ``command`` and return its standard output.

    Raises:
        RetentionError: The command exited nonzero. The message ends with its standard error.
    """
    completed = subprocess.run(
        list(command), capture_output=True, text=True, timeout=timeout, check=False
    )
    if completed.returncode != 0:
        stderr = completed.stderr.strip()[-_STDERR_TAIL:]
        raise RetentionError(
            f"{command[0]} {command[1]} exited {completed.returncode}: {stderr}"
        )
    return completed.stdout


def parse_backups(listing: str) -> list[Backup]:
    """Return the backups of ``backup-list --detail --json`` output, oldest first.

    ``backup-list`` prints nothing on standard output when the archive holds no backup.
    """
    if not listing.strip():
        return []
    return sorted(
        Backup(
            finished=datetime.fromisoformat(entry["finish_time"]),
            name=entry["backup_name"],
            finish_lsn=int(entry["finish_lsn"]),
        )
        for entry in json.loads(listing)
    )


def list_backups(run: Runner) -> list[Backup]:
    """List the archive's base backups, oldest first."""
    return parse_backups(run(["wal-g", "backup-list", "--detail", "--json"]))


def make_plan(backups: Sequence[Backup], now: datetime, retain_days: int) -> Plan:
    """Pick the backup to restore and the boundary of the purge.

    Raises:
        RetentionError: The archive holds no base backup.
    """
    if not backups:
        raise RetentionError("the archive holds no base backup")
    ordered = sorted(backups)
    cutoff = now - timedelta(days=retain_days)
    old = [backup for backup in ordered if backup.finished <= cutoff]
    boundary = old[-1] if old else None
    check = boundary or ordered[0]
    return Plan(
        check=check.name,
        boundary=boundary.name if boundary else None,
        cutoff=cutoff.isoformat(),
        newest=ordered[-1].name,
        newest_finish_lsn=ordered[-1].finish_lsn,
        kept=sum(1 for backup in ordered if backup.finished >= check.finished),
        older=[backup.name for backup in ordered if backup.finished < check.finished],
    )


def parse_lsn(text: str) -> int:
    """Return the number of a WAL position written as ``hi/lo`` in hexadecimal."""
    high, low = text.split("/")
    return (int(high, 16) << 32) + int(low, 16)


def read_restore(text: str) -> dict[str, object]:
    """Read the ``key=value`` lines that ``restore_check.sh`` writes.

    ``database=`` lines repeat, one for each database, and become the ``databases`` list.
    """
    result: dict[str, object] = {}
    databases: list[str] = []
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if not separator:
            continue
        if key == "database":
            databases.append(value)
        else:
            result[key] = value
    result["databases"] = databases
    return result


def purge_refusal(
    plan: Plan, restore: Mapping[str, object], backups: Sequence[Backup], min_backups: int
) -> str | None:
    """Return why the purge must not run, or ``None`` when every guard passes."""
    if restore.get("result") != "ok":
        return "the restore check did not pass"
    if restore.get("backup") != plan.check:
        return f"the restore checked {restore.get('backup')}, not {plan.check}"
    redo_done = restore.get("redo_done")
    if not isinstance(redo_done, str) or not redo_done:
        return "the restore check found no end of redo"
    if parse_lsn(redo_done) < plan.newest_finish_lsn:
        return f"the replay ended at {redo_done}, before the stop point of {plan.newest}"
    if plan.boundary is None:
        return None
    names = [backup.name for backup in sorted(backups)]
    if plan.boundary not in names:
        return f"the boundary {plan.boundary} is no longer listed"
    kept = len(names) - names.index(plan.boundary)
    if kept < min_backups:
        return f"only {kept} backups remain from {plan.boundary} on, fewer than {min_backups}"
    return None


def _setting(env: Mapping[str, str], name: str, default: int) -> int:
    value = int(env.get(name, default))
    if value < 0:
        raise RetentionError(f"{name} must not be negative, not {value}")
    return value


def plan_step(
    env: Mapping[str, str],
    run: Runner,
    now: datetime,
    out: Path,
    check_file: Path,
    tools: Path | None,
) -> Plan:
    """Write the plan and the name of the backup to restore, and copy the restore tools."""
    plan = make_plan(
        list_backups(run), now, _setting(env, "WALG_RETAIN_DAYS", DEFAULT_RETAIN_DAYS)
    )
    out.write_text(json.dumps(asdict(plan), indent=2) + "\n")
    check_file.write_text(plan.check + "\n")
    if tools is not None:
        tools.mkdir(parents=True, exist_ok=True)
        walg = shutil.which("wal-g")
        if walg is None:
            raise RetentionError("wal-g is not on PATH")
        for source, name in ((Path(walg), "wal-g"), (RESTORE_SCRIPT, "restore_check.sh")):
            shutil.copyfile(source, tools / name)
            (tools / name).chmod(0o755)
    return plan


def purge_step(
    env: Mapping[str, str], run: Runner, plan: Plan, restore: Mapping[str, object]
) -> dict[str, object]:
    """Delete the backups and WAL older than the boundary when every guard passes.

    Returns:
        What the step did: ``deleted`` names the backups that the listing no longer shows.

    Raises:
        RetentionError: A guard refused the purge, or a command failed.
    """
    min_backups = _setting(env, "WALG_RETAIN_MIN_BACKUPS", DEFAULT_MIN_BACKUPS)
    before = list_backups(run)
    refusal = purge_refusal(plan, restore, before, min_backups)
    if refusal is not None:
        raise RetentionError(f"purge refused: {refusal}")
    if plan.boundary is None:
        return {"purge": "none", "detail": f"no backup finished before {plan.cutoff}"}
    run(["wal-g", "delete", "before", plan.boundary, "--confirm"])
    after = list_backups(run)
    names_after = {backup.name for backup in after}
    if plan.boundary not in names_after:
        raise RetentionError(f"the boundary {plan.boundary} is gone after the delete")
    return {
        "purge": "done",
        "boundary": plan.boundary,
        "deleted": [backup.name for backup in before if backup.name not in names_after],
        "kept": [backup.name for backup in after],
    }


def _now() -> datetime:
    return datetime.now(UTC)


def _run(command: Sequence[str]) -> str:
    timeout = DELETE_TIMEOUT_SECONDS if command[1] == "delete" else LIST_TIMEOUT_SECONDS
    return run_command(command, timeout)


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """Run one step, print its JSON result, and return 1 when it fails or refuses."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan_parser = steps.add_parser("plan", help="write the plan and copy the restore tools")
    plan_parser.add_argument("--out", type=Path, required=True)
    plan_parser.add_argument("--check-file", type=Path, required=True)
    plan_parser.add_argument("--tools", type=Path)
    purge_parser = steps.add_parser("purge", help="delete what the checked plan allows")
    purge_parser.add_argument("--plan", type=Path, required=True)
    purge_parser.add_argument("--restore", type=Path, required=True)
    args = parser.parse_args(argv)
    environment = os.environ if env is None else env
    try:
        if args.step == "plan":
            plan = plan_step(environment, _run, _now(), args.out, args.check_file, args.tools)
            result: dict[str, object] = {"step": "plan", **asdict(plan)}
        else:
            plan = Plan(**json.loads(args.plan.read_text()))
            restore = read_restore(args.restore.read_text())
            result = {"step": "purge", **purge_step(environment, _run, plan, restore)}
    except (
        RetentionError,
        subprocess.TimeoutExpired,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        print(
            json.dumps(
                {"step": args.step, "ok": False, "error": f"{type(error).__name__}: {error}"}
            )
        )
        return 1
    print(json.dumps({"ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
