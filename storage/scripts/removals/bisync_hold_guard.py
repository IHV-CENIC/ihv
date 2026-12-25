"""Put back each file that an IHV-UPLOAD bisync run held without a reason.

bisync carries a delete from one drive to the other: it moves the copy on the other drive into
``IHV-UPLOAD-HOLD/bisync/<run stamp>/`` on that drive. A file that is missing on one drive is
not by itself a reason to hide the other copy. After each run this guard reads the two hold
folders of the run. A held file has a reason when one of these holds:

- ``replaced``: the tree of its drive still has the path. bisync copied a newer version over
  the file, and the hold keeps the older version.
- ``ledger``: the removal ledger names the path on either drive. The duplicate removal tool
  removed the file on purpose.
- ``reconcile``: a pre-upload reconcile report of the last three days moved the archive copy,
  and its destination, or its hold path, has a file of the same size.

The guard moves each other held file back to its path in the tree of its drive, and the next
bisync run copies it to the other drive again. It never writes over a file. It decides every
held file before it moves one, so a failed read moves nothing. It writes a state file for the
watchdog with the exit status of bisync, the counts, and the last restore.

Under launchd only the rclone binary may use the removable volumes, so each read and each move
on a drive runs through rclone. Python reads only what rclone prints, and it writes only the
state file on the internal drive.

Exit codes:
    0: Each held file had a reason.
    1: The guard moved at least one held file back.
    2: A read, a report, or a move failed. The state file names the error.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import cache
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
import unicodedata

from storage.scripts.removals import removal_ledger

REPORT_NAME = "preupload-reconcile-report.json"
REPORT_DAYS = 3
EXPLAINING_ACTIONS = frozenset({"moved", "duplicate_held", "already_reconciled"})
STATE_VERSION = 1
LISTED_PATHS = 50
_RUN_STAMP = "%Y%m%dT%H%M%SZ"
# rclone exits 3 for a missing directory and 4 for a missing file.
_NOT_FOUND = frozenset({3, 4})


class GuardError(RuntimeError):
    """A read or a move failed, so the guard cannot decide or restore a held file."""


@dataclass(frozen=True)
class Rclone:
    """Run rclone for each read and each move on a drive.

    Attributes:
        binary: The rclone executable.
    """

    binary: str = "rclone"

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.binary, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def _checked(self, *args: str) -> subprocess.CompletedProcess[str] | None:
        """Return the result, or ``None`` when the path does not exist."""

        result = self._run(*args)
        if result.returncode in _NOT_FOUND:
            return None
        if result.returncode != 0:
            raise GuardError(
                f"rclone {args[0]} {args[-1]} exited {result.returncode}: "
                f"{result.stderr.strip()[-300:]}"
            )
        return result

    def files(self, folder: str) -> list[tuple[str, int]]:
        """Return the relative path and the size of each file below ``folder``."""

        result = self._checked(
            "lsjson", "-R", "--files-only", "--no-mimetype", "--links", folder
        )
        if result is None:
            return []
        try:
            return [(entry["Path"], int(entry["Size"])) for entry in json.loads(result.stdout)]
        except (KeyError, TypeError, ValueError) as exc:
            raise GuardError(f"rclone lsjson {folder} printed no listing: {exc}") from exc

    def size(self, path: str) -> int | None:
        """Return the size of the file at ``path``, or ``None`` when no file is there."""

        entry = self._stat(path)
        if entry is None or entry.get("IsDir"):
            return None
        try:
            return int(entry["Size"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GuardError(f"rclone lsjson --stat {path} printed no size: {exc}") from exc

    def exists(self, path: str) -> bool:
        """Return whether a file, a folder, or a link is at ``path``."""

        return self._stat(path) is not None

    def _stat(self, path: str) -> dict[str, Any] | None:
        result = self._checked("lsjson", "--stat", "--no-mimetype", "--links", path)
        if result is None:
            return None
        try:
            entry = json.loads(result.stdout)
        except ValueError as exc:
            raise GuardError(f"rclone lsjson --stat {path} printed no entry: {exc}") from exc
        if not isinstance(entry, dict):
            raise GuardError(f"rclone lsjson --stat {path} printed no entry")
        return entry

    def folders(self, folder: str) -> list[str]:
        """Return the names of the folders directly below ``folder``."""

        result = self._checked("lsf", "--dirs-only", folder)
        if result is None:
            return []
        return [line.rstrip("/") for line in result.stdout.splitlines() if line]

    def text(self, path: str) -> str | None:
        """Return the text of the file at ``path``, or ``None`` when it does not exist."""

        result = self._checked("cat", path)
        return None if result is None else result.stdout

    def move_back(self, source: str, target: str) -> None:
        """Move ``source`` to ``target`` and never write over a file at ``target``."""

        if self.exists(target):
            raise GuardError(f"{target} exists, so {source} stays held")
        self._checked("moveto", "--immutable", "--links", source, target)
        if self.size(target) is None:
            raise GuardError(f"rclone moved nothing from {source} to {target}")


@dataclass(frozen=True)
class Drive:
    """One synced drive of the run.

    Attributes:
        tree: The ``IHV-UPLOAD`` folder of the drive.
        hold: The hold folder of this run on the drive.
    """

    tree: str
    hold: str


@dataclass(frozen=True)
class Held:
    """One file in a hold folder of the run, with its reason or none.

    Attributes:
        drive: The drive whose hold has the file.
        path: The path below the hold folder, the same as below the tree.
        size: Size in bytes.
        reason: ``replaced``, ``ledger``, ``reconcile``, or empty for no reason.
    """

    drive: Drive
    path: str
    size: int
    reason: str


def _join(root: str, relative: str) -> str:
    return f"{root.rstrip('/')}/{relative}"


def _key(path: str) -> str:
    """Return the absolute path in NFC, the form rclone prints for macOS names."""

    return unicodedata.normalize("NFC", os.path.abspath(path))


def reconcile_moves(rclone: Rclone, reports_root: str, since: datetime) -> dict[str, str]:
    """Map each source path that a reconcile moved since ``since`` to its new path.

    Raises:
        GuardError: A report is not JSON.
    """

    moves: dict[str, str] = {}
    for name in sorted(rclone.folders(reports_root)):
        try:
            stamp = datetime.strptime(name, _RUN_STAMP).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if stamp < since:
            continue
        path = _join(_join(reports_root, name), REPORT_NAME)
        text = rclone.text(path)
        if text is None:
            continue
        try:
            report = json.loads(text)
        except ValueError as exc:
            raise GuardError(f"{path} is not JSON: {exc}") from exc
        if report.get("dry_run"):
            continue
        for row in report.get("moves", []):
            new_path = row.get("hold_path") or row.get("destination")
            if row.get("action") in EXPLAINING_ACTIONS and row.get("source") and new_path:
                moves[_key(row["source"])] = new_path
    return moves


def decide(
    rclone: Rclone,
    drives: Sequence[Drive],
    *,
    removed: Callable[[], frozenset[str]],
    moves: Callable[[], dict[str, str]],
) -> list[Held]:
    """Give each file in a hold folder of the run its reason, or none.

    Args:
        rclone: The rclone runner.
        drives: Both drives of the run.
        removed: Returns the absolute paths of the removal ledger. Read only when needed.
        moves: Returns the reconcile moves. Read only when needed.

    Returns:
        Each held file, with an empty reason when the guard must put it back.
    """

    decided = []
    for drive in drives:
        for path, size in rclone.files(drive.hold):
            twins = [_key(_join(each.tree, path)) for each in drives]
            if rclone.size(_join(drive.tree, path)) is not None:
                reason = "replaced"
            elif any(twin in removed() for twin in twins):
                reason = "ledger"
            elif any(twin in moves() and rclone.size(moves()[twin]) == size for twin in twins):
                reason = "reconcile"
            else:
                reason = ""
            decided.append(Held(drive=drive, path=path, size=size, reason=reason))
    return decided


def write_state(path: Path, state: dict[str, Any]) -> None:
    """Replace the state file in one step, readable only by our user."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False, encoding="utf-8"
    ) as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.chmod(handle.name, 0o600)
    os.replace(handle.name, path)


def _previous(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def run(args: argparse.Namespace, rclone: Rclone) -> int:
    """Decide and restore the held files of one run, and write the state file.

    Returns:
        The exit code that the module docstring describes.
    """

    drives = (
        Drive(tree=args.external_tree, hold=args.external_hold),
        Drive(tree=args.nvme_tree, hold=args.nvme_hold),
    )
    since = datetime.strptime(args.run_stamp, _RUN_STAMP).replace(
        tzinfo=timezone.utc
    ) - timedelta(days=REPORT_DAYS)

    @cache
    def removed() -> frozenset[str]:
        text = rclone.text(args.ledger) or ""
        paths = removal_ledger.removed_paths(removal_ledger.parse(text, source=args.ledger))
        return frozenset(_key(path) for path in paths)

    @cache
    def moves() -> dict[str, str]:
        return reconcile_moves(rclone, args.reports_root, since)

    decided: list[Held] = []
    restored: list[str] = []
    error = ""
    try:
        decided = decide(rclone, drives, removed=removed, moves=moves)
        for held in decided:
            if not held.reason:
                target = _join(held.drive.tree, held.path)
                rclone.move_back(_join(held.drive.hold, held.path), target)
                restored.append(target)
                print(f"Restored a held file without a reason: {target}", flush=True)
    except (GuardError, OSError, ValueError) as exc:
        # GuardError covers rclone, ValueError a bad ledger line, OSError a missing rclone.
        error = str(exc)
        print(f"ERROR: bisync hold guard: {error}", flush=True)

    previous = _previous(args.state_file)
    finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_state(
        args.state_file,
        {
            "version": STATE_VERSION,
            "run_stamp": args.run_stamp,
            "finished_at": finished,
            "bisync_status": args.bisync_status,
            "held_count": len(decided),
            "reasons": dict(Counter(held.reason for held in decided if held.reason)),
            "restored_count": len(restored),
            "restored": restored[:LISTED_PATHS],
            "error": error,
            "last_restore_at": finished if restored else previous.get("last_restore_at", ""),
            "last_restored": (
                restored[:LISTED_PATHS] if restored else previous.get("last_restored", [])
            ),
        },
    )
    print(
        f"bisync hold guard: {len(decided)} held, {len(restored)} restored, "
        f"reasons {dict(Counter(held.reason for held in decided if held.reason))}",
        flush=True,
    )
    if error:
        return 2
    return 1 if restored else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run-stamp", required=True, help="UTC stamp of the bisync run.")
    parser.add_argument("--external-tree", required=True)
    parser.add_argument("--external-hold", required=True)
    parser.add_argument("--nvme-tree", required=True)
    parser.add_argument("--nvme-hold", required=True)
    parser.add_argument("--ledger", default=str(removal_ledger.DEFAULT_LEDGER))
    parser.add_argument("--reports-root", required=True)
    parser.add_argument("--bisync-status", type=int, required=True)
    parser.add_argument("--state-file", type=Path, required=True)
    parser.add_argument("--rclone", default="rclone")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the guard for one bisync run.

    Returns:
        The exit code that the module docstring describes.
    """

    args = _parser().parse_args(argv)
    return run(args, Rclone(args.rclone))


if __name__ == "__main__":
    raise SystemExit(main())
