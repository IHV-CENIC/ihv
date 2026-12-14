#!/usr/bin/env python3
"""Land new Mac Studio media in S3 within minutes of its arrival.

The nightly upload copies the external ``IHV-UPLOAD`` tree once a day. Between two nightly
runs, a new capture exists only on the Mac Studio drives and in two-way sync folders, and a
single delete there could destroy it. This job closes that window. Every few minutes it walks
the trees, finds the files that its ledger has not seen, and copies each one to the S3 key that
the nightly uses, once the file stops changing.

The job only reads local files and only adds S3 objects or versions. It never moves or deletes
a file on either side. It holds the local media-tree lock while it walks and selects, so it
never reads a tree while bisync or the nightly reconciler moves files in it. It copies after it
releases the lock, so a long upload never blocks those jobs.

A file is new when its path, size, and modification time are not in the ledger. A card copy
keeps the camera's modification and birth times, so only the inode change time shows when a
file arrived. The first walk of the nightly's own source tree seeds the ledger with each file
whose change time is before the start of the last successful nightly run, because the nightly
copied those. The other trees never seed. They wait for that seed, and then land each version
that the ledger lacks, because a file can reach them after the nightly read its source tree.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack, closing
from dataclasses import dataclass
from datetime import datetime, timezone
import fnmatch
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import tempfile
from typing import Any

from common.io.json_helpers import load_json_object, write_json_object_atomically
from common.values.time_helpers import parse_aware_rfc3339_utc
from storage.scripts.locks.local_operation_lock import DEFAULT_LOCK_FILE, hold_lock


STATE_DIRECTORY = Path.home() / "Library/Application Support/IHV"
# The nightly raw upload filters from upload_ihv_data.sh, in rclone pattern syntax. A test
# keeps the two lists equal, so this job lands exactly the files that the nightly copies.
RAW_EXCLUDES = (
    ".DS_Store",
    "**/.DS_Store",
    "._*",
    "**/._*",
    ".*.~*",
    "**/.*.~*",
    ".sync_*.db*",
    "**/.sync_*.db*",
    "*-chunking-*-*-*",
    "**/*-chunking-*-*-*",
    "_dagster_artifacts/**",
    "_watch/**",
    "_coordination/**",
)
_EXCLUDED_FOLDERS = frozenset(p[: -len("/**")] for p in RAW_EXCLUDES if p.endswith("/**"))
_EXCLUDED_NAMES = tuple(
    sorted({p.removeprefix("**/") for p in RAW_EXCLUDES if not p.endswith("/**")})
)

CopyFiles = Callable[[Path, Sequence[str], str], None]


@dataclass(frozen=True, slots=True)
class LocalFile:
    """One regular file in a tree, with the stat fields that selection uses."""

    path: str
    size: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True)
class LandingSettings:
    """Trees, destination, and internal-disk files for one landing run.

    Attributes:
        nightly_tree: The nightly upload's source tree. Its first walk seeds the ledger, and
            later walks run when the last one is older than ``nightly_tree_interval_seconds``.
        trees: Trees walked on every run, once the nightly tree has seeded the ledger.
        destination: rclone path of the S3 prefix, such as ``:s3:ihv-cenic/IHV_UPLOAD``.
        ledger_file: SQLite ledger of landed file versions and walked trees.
        state_file: JSON state read by the Mac archive watchdog.
        nightly_state_file: Nightly-upload state that gives the seed time.
        lock_file: Local media-tree lock shared with bisync and the nightly.
        settle_seconds: Minimum age of a file's change time before it lands.
        nightly_tree_interval_seconds: Shortest time between two walks of the nightly tree.
        lock_wait_seconds: Longest wait for the local lock before the run skips.
    """

    nightly_tree: Path
    trees: tuple[Path, ...]
    destination: str
    ledger_file: Path = STATE_DIRECTORY / "media-landing.sqlite"
    state_file: Path = STATE_DIRECTORY / "media-landing-state.json"
    nightly_state_file: Path = STATE_DIRECTORY / "nightly-upload-state.json"
    lock_file: Path = DEFAULT_LOCK_FILE
    settle_seconds: float = 300.0
    nightly_tree_interval_seconds: float = 3600.0
    lock_wait_seconds: float = 60.0


def is_excluded(relative_path: str) -> bool:
    """Return whether the nightly raw filters exclude one tree-relative POSIX path."""

    *folders, name = relative_path.split("/")
    if _EXCLUDED_FOLDERS.intersection(folders):
        return True
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in _EXCLUDED_NAMES)


def partition_unlanded(
    unlanded: Iterable[LocalFile],
    *,
    now_ns: int,
    settle_ns: int,
    seed_cutoff_ns: int | None,
) -> tuple[list[LocalFile], list[LocalFile], list[LocalFile]]:
    """Split files that the ledger has not seen into seed, ready, and waiting lists.

    Args:
        unlanded: Files whose path, size, and modification time are not in the ledger.
        now_ns: Observation time in nanoseconds since the epoch.
        settle_ns: Minimum age of a change time before a file can land.
        seed_cutoff_ns: Start of the last successful nightly run on the nightly tree's first
            walk, and ``None`` on every other walk.

    Returns:
        Files to record without a copy because the nightly copied them, files to copy now,
        and files that changed too recently to copy.
    """

    seed: list[LocalFile] = []
    ready: list[LocalFile] = []
    waiting: list[LocalFile] = []
    for local in unlanded:
        if seed_cutoff_ns is not None and local.ctime_ns < seed_cutoff_ns:
            seed.append(local)
        elif now_ns - local.ctime_ns >= settle_ns:
            ready.append(local)
        else:
            waiting.append(local)
    return seed, ready, waiting


def scan_tree(root: Path, folder_errors: list[str]) -> Iterator[LocalFile]:
    """Yield the regular files below one tree root that the nightly raw filters keep.

    The root checks run before this returns. The walk runs as the caller iterates, so a
    tree of 500,000 files never sits in memory.

    Args:
        root: Tree root, such as ``/Volumes/ihv-cenic-nvme/IHV-UPLOAD``.
        folder_errors: Receives one message for each folder that the walk cannot read. The
            walk continues past it. A folder that a concurrent move removed is not an error.

    Raises:
        OSError: If the root is on an unmounted ``/Volumes`` path or is missing.
    """

    parts = root.parts
    if len(parts) > 2 and parts[1] == "Volumes" and not os.path.ismount(Path(*parts[:3])):
        raise OSError(f"volume is not mounted: {Path(*parts[:3])}")
    if not root.is_dir():
        raise FileNotFoundError(f"tree root is missing: {root}")
    return _walk(root, folder_errors)


def _walk(root: Path, folder_errors: list[str]) -> Iterator[LocalFile]:
    def record(error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            folder_errors.append(f"cannot read {error.filename}: {error.strerror}")

    for directory, folder_names, file_names in os.walk(root, onerror=record):
        relative_directory = Path(directory).relative_to(root).as_posix()
        prefix = "" if relative_directory == "." else f"{relative_directory}/"
        folder_names[:] = [name for name in folder_names if name not in _EXCLUDED_FOLDERS]
        for name in file_names:
            relative = f"{prefix}{name}"
            if is_excluded(relative):
                continue
            try:
                info = os.lstat(os.path.join(directory, name))
            except OSError as error:
                record(error)
                continue
            if stat.S_ISREG(info.st_mode):
                yield LocalFile(relative, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def rclone_copy(rclone: str = "rclone") -> CopyFiles:
    """Return a copy function that sends listed tree-relative files to an rclone path.

    rclone skips a listed file that no longer exists, and skips one whose destination
    already has the same size and modification time.

    Args:
        rclone: rclone executable. launchd grants removable-volume access to this binary.
    """

    def copy(root: Path, paths: Sequence[str], destination: str) -> None:
        with tempfile.TemporaryDirectory(prefix="ihv-media-landing-") as temporary:
            listing = Path(temporary) / "files.txt"
            listing.write_text("".join(f"{path}\n" for path in paths), encoding="utf-8")
            subprocess.run(
                [
                    rclone,
                    "copy",
                    str(root),
                    destination,
                    "--files-from-raw",
                    str(listing),
                    "--no-traverse",
                    "--retries",
                    "1",
                    "--transfers",
                    "4",
                    "--checkers",
                    "8",
                    "--s3-upload-concurrency",
                    "8",
                    "--stats",
                    "1m",
                    "--stats-log-level",
                    "NOTICE",
                ],
                check=True,
            )

    return copy


def run_landing(
    settings: LandingSettings,
    *,
    now: datetime | None = None,
    copy: CopyFiles | None = None,
) -> dict[str, Any]:
    """Run one landing pass and publish its state.

    Args:
        settings: Trees, destination, and internal-disk files.
        now: Observation time. Defaults to the current UTC time.
        copy: File copier. Defaults to :func:`rclone_copy`.

    Returns:
        The state written to ``settings.state_file``. Its status is ``ok``, ``skipped`` when
        another operation holds the local lock, or ``failing`` with the reasons.
    """

    started = now or datetime.now(timezone.utc)
    previous = _load_state(settings.state_file)
    counts = {"landed_files": 0, "landed_bytes": 0, "seeded_files": 0, "pending_files": 0}
    errors: list[str] = []
    skipped = ""
    walked_at = dict(previous.get("trees_walked_at") or {})
    try:
        settings.ledger_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(sqlite3.connect(settings.ledger_file)) as ledger:
            _ensure_schema(ledger)
            batches: list[tuple[Path, list[LocalFile]]] = []
            with ExitStack() as held:
                try:
                    held.enter_context(
                        hold_lock(
                            settings.lock_file,
                            operation="media-landing",
                            wait_seconds=settings.lock_wait_seconds,
                            poll_seconds=min(5.0, settings.lock_wait_seconds),
                        )
                    )
                except TimeoutError as exc:
                    skipped = f"local media-tree lock is held by {exc}"
                else:
                    batches = _select(settings, ledger, started, counts, errors)
            _copy(settings, ledger, batches, copy or rclone_copy(), started, counts, errors)
            walked_at = _walked_at(ledger)
    except (OSError, sqlite3.Error) as exc:
        errors.append(f"landing stopped: {exc}")
    status = "failing" if errors else "skipped" if skipped else "ok"
    state = {
        "version": 1,
        "status": status,
        "reason": "; ".join([*errors, skipped] if skipped else errors),
        "run_started_at": started.isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "last_success_at": (
            started.isoformat() if status == "ok" else str(previous.get("last_success_at", ""))
        ),
        "trees_walked_at": walked_at,
        **counts,
    }
    write_json_object_atomically(
        settings.state_file, state, parent_mode=0o700, file_mode=0o600
    )
    return state


def _select(
    settings: LandingSettings,
    ledger: sqlite3.Connection,
    started: datetime,
    counts: dict[str, int],
    errors: list[str],
) -> list[tuple[Path, list[LocalFile]]]:
    """Walk the due trees under the lock, record seeds, and return the files to copy.

    The nightly tree is due on its first walk, which seeds the ledger, and then once per
    interval. The other trees are due on every run, after the seed exists.
    """

    now_ns = _ns(started.timestamp())
    nightly = settings.nightly_tree
    row = ledger.execute(
        "SELECT seeded_at_ns, walked_at_ns FROM trees WHERE root = ?", (str(nightly),)
    ).fetchone()
    batches: list[tuple[Path, list[LocalFile]]] = []
    due = list(settings.trees)
    if row is None or row[0] is None:
        try:
            cutoff = _nightly_start_ns(settings.nightly_state_file)
            batches.append(
                (
                    nightly,
                    _select_tree(ledger, nightly, cutoff, now_ns, settings, counts, errors),
                )
            )
        except (OSError, ValueError) as exc:
            ledger.rollback()
            errors.append(f"{nightly}: {exc}")
            errors.append(
                f"the other trees wait for the first walk of {nightly} to seed the ledger"
            )
            return []
        ledger.execute(
            "INSERT INTO trees (root, seeded_at_ns) VALUES (?, ?) "
            "ON CONFLICT (root) DO UPDATE SET seeded_at_ns = excluded.seeded_at_ns",
            (str(nightly), now_ns),
        )
        ledger.commit()
    elif row[1] is None or now_ns - row[1] >= _ns(settings.nightly_tree_interval_seconds):
        due.insert(0, nightly)
    for root in due:
        try:
            batches.append(
                (root, _select_tree(ledger, root, None, now_ns, settings, counts, errors))
            )
        except OSError as exc:
            errors.append(f"{root}: {exc}")
        ledger.commit()
    return batches


def _select_tree(
    ledger: sqlite3.Connection,
    root: Path,
    seed_cutoff_ns: int | None,
    now_ns: int,
    settings: LandingSettings,
    counts: dict[str, int],
    errors: list[str],
) -> list[LocalFile]:
    """Walk one tree, record its seeds, and return its files that are ready to copy.

    A later walk adds one error for each folder that it cannot read and still returns the
    files that it read. A seeding walk with such a folder records nothing, because the
    next walk would copy each unread file as new.

    Raises:
        OSError: If the root is missing or unmounted, or a seeding walk cannot read a folder.
    """

    folder_errors: list[str] = []
    unlanded = _unlanded(ledger, scan_tree(root, folder_errors))
    if folder_errors and seed_cutoff_ns is not None:
        raise OSError(f"seed walk stopped: {'; '.join(folder_errors)}")
    errors.extend(f"{root}: {message}" for message in folder_errors)
    seed, ready, waiting = partition_unlanded(
        unlanded,
        now_ns=now_ns,
        settle_ns=_ns(settings.settle_seconds),
        seed_cutoff_ns=seed_cutoff_ns,
    )
    _record(ledger, seed, source="seed", at_ns=now_ns)
    counts["seeded_files"] += len(seed)
    counts["pending_files"] += len(waiting)
    return ready


def _copy(
    settings: LandingSettings,
    ledger: sqlite3.Connection,
    batches: Sequence[tuple[Path, list[LocalFile]]],
    copy: CopyFiles,
    started: datetime,
    counts: dict[str, int],
    errors: list[str],
) -> None:
    """Copy each selected batch after the lock is released, then record what landed."""

    now_ns = _ns(started.timestamp())
    for root, ready in batches:
        if ready:
            try:
                copy(root, [local.path for local in ready], settings.destination)
            except (subprocess.CalledProcessError, OSError) as exc:
                errors.append(f"{root}: rclone copy failed: {exc}")
                continue
            landed = [local for local in ready if _unchanged(root, local)]
            _record(ledger, landed, source=f"landed:{root}", at_ns=now_ns)
            counts["landed_files"] += len(landed)
            counts["landed_bytes"] += sum(local.size for local in landed)
        ledger.execute(
            "INSERT INTO trees (root, walked_at_ns) VALUES (?, ?) "
            "ON CONFLICT (root) DO UPDATE SET walked_at_ns = excluded.walked_at_ns",
            (str(root), now_ns),
        )
        ledger.commit()


def _ns(seconds: float) -> int:
    return int(seconds * 1_000_000_000)


def _ensure_schema(ledger: sqlite3.Connection) -> None:
    ledger.execute(
        "CREATE TABLE IF NOT EXISTS landed (path TEXT NOT NULL, size INTEGER NOT NULL, "
        "mtime_ns INTEGER NOT NULL, source TEXT NOT NULL, recorded_at_ns INTEGER NOT NULL, "
        "PRIMARY KEY (path, size, mtime_ns)) WITHOUT ROWID"
    )
    ledger.execute(
        "CREATE TABLE IF NOT EXISTS trees "
        "(root TEXT PRIMARY KEY, seeded_at_ns INTEGER, walked_at_ns INTEGER)"
    )


def _unlanded(ledger: sqlite3.Connection, files: Iterable[LocalFile]) -> list[LocalFile]:
    """Return the walked files whose exact version is not in the ledger, in path order."""

    ledger.execute(
        "CREATE TEMP TABLE IF NOT EXISTS walked "
        "(path TEXT, size INTEGER, mtime_ns INTEGER, ctime_ns INTEGER)"
    )
    ledger.execute("DELETE FROM walked")
    ledger.executemany(
        "INSERT INTO walked VALUES (?, ?, ?, ?)",
        ((f.path, f.size, f.mtime_ns, f.ctime_ns) for f in files),
    )
    rows = ledger.execute(
        "SELECT w.path, w.size, w.mtime_ns, w.ctime_ns FROM walked w WHERE NOT EXISTS "
        "(SELECT 1 FROM landed l WHERE l.path = w.path AND l.size = w.size "
        "AND l.mtime_ns = w.mtime_ns) ORDER BY w.path"
    ).fetchall()
    ledger.execute("DELETE FROM walked")
    return [LocalFile(*row) for row in rows]


def _record(
    ledger: sqlite3.Connection, files: Sequence[LocalFile], *, source: str, at_ns: int
) -> None:
    ledger.executemany(
        "INSERT OR IGNORE INTO landed VALUES (?, ?, ?, ?, ?)",
        ((f.path, f.size, f.mtime_ns, source, at_ns) for f in files),
    )


def _walked_at(ledger: sqlite3.Connection) -> dict[str, str]:
    """Return the last completed walk of each tree, for the watchdog."""

    return {
        root: datetime.fromtimestamp(walked_ns / 1e9, timezone.utc).isoformat()
        for root, walked_ns in ledger.execute(
            "SELECT root, walked_at_ns FROM trees WHERE walked_at_ns IS NOT NULL ORDER BY root"
        )
    }


def _unchanged(root: Path, local: LocalFile) -> bool:
    """Return whether a copied file keeps its selected size and modification time.

    A file that moved or cannot be read stays out of the ledger, so a later run checks it.
    """

    try:
        info = os.lstat(root / local.path)
    except OSError:
        return False
    return info.st_size == local.size and info.st_mtime_ns == local.mtime_ns


def _nightly_start_ns(path: Path) -> int:
    """Return the start of the last successful nightly run, the seed time.

    Raises:
        ValueError: If the nightly state is missing, unreadable, or not ``ok``.
    """

    try:
        nightly = load_json_object(path)
    except OSError as exc:
        raise ValueError(f"cannot read the nightly state to seed the ledger: {exc}") from exc
    if nightly.get("status") != "ok":
        raise ValueError(
            "the ledger seeds from a successful nightly run, and the nightly state is "
            f"{nightly.get('status', 'unknown')!r}"
        )
    started = parse_aware_rfc3339_utc(str(nightly.get("run_started_at", "")))
    return _ns(started.timestamp())


def _load_state(path: Path) -> dict[str, Any]:
    try:
        return load_json_object(path)
    except (OSError, ValueError):
        return {}


def parse_args(argv: Sequence[str] | None = None) -> LandingSettings:
    """Parse the wrapper's arguments into landing settings."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--nightly-tree", type=Path, required=True)
    parser.add_argument("--tree", type=Path, action="append", default=[])
    parser.add_argument("--destination", required=True)
    args = parser.parse_args(argv)
    return LandingSettings(
        nightly_tree=args.nightly_tree,
        trees=tuple(args.tree),
        destination=args.destination,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one landing pass. Return 1 when it fails, so launchd records the exit code."""

    state = run_landing(parse_args(argv))
    summary = (
        f"media landing {state['status']}: landed={state['landed_files']} "
        f"seeded={state['seeded_files']} pending={state['pending_files']} {state['reason']}"
    )
    print(summary.rstrip())
    return 1 if state["status"] == "failing" else 0


if __name__ == "__main__":
    raise SystemExit(main())
