#!/usr/bin/env python3
"""Push the Mac Studio trees one way to the Nextcloud shares, and hold what the Mac removes.

The Nextcloud desktop client synced both shares in two directions, so a change on the server
could delete or replace a Mac Studio file. This job replaces the client. It only reads the
local trees, so no server change can reach a Mac Studio file.

Each run sends the files that media landing put in S3 since the last push to the
``IHV-UPLOAD`` share. Once a day it runs ``rclone sync`` for each share. The sync uploads each
new or changed local file. It moves each server file that the Mac no longer has, and the old
version of each file that it replaces, into a dated holding folder on the server. It never
deletes a server file. ``--max-delete`` stops a sync that would hold more files than expected,
such as after a drive goes missing. A file that the Mac moved keeps its name, size, and
time, so ``--track-renames`` renames it on the server. A rename uploads and holds nothing and
does not count toward the cap, so a move of any size finishes in one sync. Before the syncs,
the job moves on the server each file that the Mac moved from one share to another, which
``--track-renames`` cannot see (:mod:`storage.scripts.landing.nextcloud_share_moves`).

Nextcloud joins the chunks of a large upload after the last chunk arrives, and the request
that asks for it waits until the file is whole. That takes more than 5 minutes for a file of
about 10 GB, so the rclone timeout is long enough for the largest video we keep.

While a run works, the state file names its process, start, and phase in ``running``, so the
watchdog can tell a long sync from a stopped job.

A held server file that no sync or push saw on the Mac is a server-only file. A replaced
server version that differs from the last version a sync or push saw on the Mac is a version
that the Mac never had. The state lists both, and the Mac archive watchdog alerts on them.

The job refuses to run while the Nextcloud client runs. The client would see each held file
as a server delete and remove the local copy.

rclone writes each command's log at debug level, because only that level shows low-level
retries. The job keeps the compressed log of a failed command and deletes the others.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from fnmatch import fnmatchcase
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from typing import Any

from common.io.json_helpers import (
    load_json_object_or_empty,
    write_json_object_atomically,
)
from common.values.time_helpers import parse_aware_rfc3339_utc
from storage.scripts.landing import nextcloud_share_moves
from storage.scripts.landing.landing_ledger import (
    landed_since,
    newest_recorded_ns,
    read_ledger,
)
from storage.scripts.landing.run_state import finish_run


STATE_DIRECTORY = Path.home() / "Library/Application Support/IHV"
LOG_DIRECTORY = Path.home() / "Library/Logs/ihv"
# Client and macOS bookkeeping files, in rclone pattern syntax. These match the bisync
# filters in storage/macos/run-ihv-upload-bisync.sh plus the client's own logs.
EXCLUDES = (
    ".DS_Store",
    "**/.DS_Store",
    "._*",
    "**/._*",
    ".ArchiveServiceTemp*",
    ".sync_*.db*",
    "**/.sync_*.db*",
    "*-chunking-*-*-*",
    "**/*-chunking-*-*-*",
    ".nextcloudsync.log",
    ".owncloudsync.log",
)
EXCLUDED_NAMES = tuple(pattern.removeprefix("**/") for pattern in EXCLUDES)
# The file and folder names that Nextcloud 35 refuses under its Windows file name rules, as
# the public capabilities of nextcloud.nrp-nautilus.io gave them on December 26, 2026: a name
# with one of these characters, a name that ends in a space, a dot, or a part extension, a
# reserved device name before the first dot, and .htaccess. The server answers 400 to each
# upload of such a name, so on December 25 one such file failed each sync. Python and the Go
# regexp of rclone read the pattern alike. rclone shows a control character of a local name
# as its Unicode picture, so only a listed copy meets a raw newline.
REFUSED_NAME = (
    r'(?i:[^/]*[\\<>:"|?*\n][^/]*|[^/]*[ .]|[^/]*\.(?:part|filepart)'
    r"|(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\.[^/]*)?|\.htaccess)"
)
_REFUSED = re.compile(REFUSED_NAME)
# The rclone filters of a refused file name and of each path below a refused folder name.
REFUSED_EXCLUDES = ("{{" + REFUSED_NAME + "}}", "{{" + REFUSED_NAME + "}}/**")
REPORT_SIGNS = {"=": "unchanged", "+": "uploaded", "*": "replaced", "-": "held", "!": "errors"}
# rclone logs each rename at INFO level, with the old path in Go quotes.
RENAMED = re.compile(r' INFO  : (?P<new>.+): Renamed from (?P<old>".*")$')
# rclone logs each file that it moves on the server at INFO level.
MOVED = re.compile(r" INFO  : .+: Moved \(server-side\)")
# The longest wait for one server request. On December 24, 2026, Nextcloud took more than
# 5 minutes, the rclone default, to join the chunks of each upload of 10 GB or more. rclone
# then sent the join again, got 423 Locked while the server still worked, and uploaded the
# whole file again.
RCLONE_TIMEOUT = "3h"

RunCommand = Callable[[Sequence[str]], None]
ListCommand = Callable[[Sequence[str]], str]
Version = tuple[int | None, int | None]
ClientRunning = Callable[[], bool]


@dataclass(frozen=True)
class Share:
    """One Nextcloud share and the local trees that feed it.

    Attributes:
        name: Folder under the remote root, such as ``IHV-UPLOAD``.
        sources: Local trees. A path in more than one tree comes from the first one.
    """

    name: str
    sources: tuple[Path, ...]


@dataclass(frozen=True)
class PushSettings:
    """Shares, remote, and internal-disk files for one push run.

    Attributes:
        shares: Shares to sync once a day. The landing push sends to ``landing_share``.
        remote: rclone remote root that holds the shares, such as ``nextcloud:``.
        landing_share: Share that receives the files that media landing puts in S3.
        hold_folder: Server folder outside every share for held files.
        max_moves: Largest number of server files that one sync of one share can hold.
        dry_run: Report what a sync would do, and change nothing on the server.
        sync_interval_seconds: Shortest time between two syncs of a share.
        retry_interval_seconds: Wait after the first failed sync of a share. The wait
            doubles after each further failure, up to ``sync_interval_seconds``.
        landing_ledger: Media-landing ledger that lists each file landed in S3.
        database: This job's record of known server paths and the landing push mark.
        state_file: JSON state read by the Mac archive watchdog.
        rclone: rclone executable. launchd grants removable-volume access to this binary.
        rclone_log_dir: Folder for the compressed debug logs of failed rclone commands.
        kept_rclone_logs: Number of the newest logs that ``rclone_log_dir`` keeps.
    """

    shares: tuple[Share, ...]
    remote: str
    landing_share: str = "IHV-UPLOAD"
    hold_folder: str = "IHV-PUSH-HOLD"
    max_moves: int = 2000
    dry_run: bool = False
    sync_interval_seconds: float = 23.5 * 3600
    retry_interval_seconds: float = 3600.0
    landing_ledger: Path = STATE_DIRECTORY / "media-landing.sqlite"
    database: Path = STATE_DIRECTORY / "nextcloud-push.sqlite"
    state_file: Path = STATE_DIRECTORY / "nextcloud-push-state.json"
    rclone: str = "rclone"
    rclone_log_dir: Path = LOG_DIRECTORY / "nextcloud-push-rclone"
    kept_rclone_logs: int = 20


def rclone_runner(command: Sequence[str]) -> None:
    """Run one rclone command and raise when it fails."""

    subprocess.run(list(command), check=True)


def rclone_lister(command: Sequence[str]) -> str:
    """Run one rclone listing command and return its standard output."""

    return subprocess.run(list(command), check=True, capture_output=True, text=True).stdout


def nextcloud_client_running() -> bool:
    """Return whether the Nextcloud desktop client may be running.

    An error from ``pgrep`` counts as running, so an unknown answer stops the push.
    """

    try:
        result = subprocess.run(
            ["pgrep", "-x", "Nextcloud"], check=False, capture_output=True, text=True
        )
    except OSError:
        return True
    return result.returncode != 1


def run_push(
    settings: PushSettings,
    *,
    now: datetime | None = None,
    run: RunCommand = rclone_runner,
    list_json: ListCommand = rclone_lister,
    client_running: ClientRunning = nextcloud_client_running,
    force_sync: bool = False,
    report_dir: Path | None = None,
) -> dict[str, Any]:
    """Run one push: send newly landed files, then sync each share that is due.

    A share is due one sync interval after its last sync. After a failed attempt it is due
    one retry interval later, and the wait doubles after each further failure, up to the
    sync interval. A sync that reaches the move cap blocks its share until a run with
    ``force_sync``. The state stays ``failing`` while a share's last attempt failed.

    Before the syncs, the run moves on the server each file that the Mac moved from one share
    to another. The state's ``share_moves`` gives the result of the last such pass, with the
    names that the server refuses.

    A dry run only reports. It skips the landing push, plans the moves without a change,
    ignores the client, and writes no state or database, so it can review a sync at any time.

    Args:
        settings: Shares, remote, and internal-disk files.
        now: Run start. Defaults to the current UTC time.
        run: rclone command runner. Defaults to :func:`rclone_runner`.
        list_json: rclone listing runner. Defaults to :func:`rclone_lister`.
        client_running: Probe for the Nextcloud desktop client.
        force_sync: Sync every share now, whatever its last attempt, even a blocked one.
        report_dir: Folder that keeps each sync's rclone ``--combined`` report.

    Returns:
        The run's state. Its status is ``ok`` or ``failing``. Except in a dry run, the
        state is also written to ``settings.state_file``.
    """

    started = now or datetime.now(timezone.utc)
    previous = load_json_object_or_empty(settings.state_file)
    shares = {name: dict(record) for name, record in (previous.get("shares") or {}).items()}
    errors: list[str] = []
    pushed = 0
    moves: dict[str, Any] = dict(previous.get("share_moves") or {})
    client = "the Nextcloud client is running, so a held file would delete its local copy"
    try:
        if not settings.dry_run and client_running():
            errors.append(client)
        else:
            with closing(_open_database(settings)) as database:
                _ensure_schema(database)
                if not settings.dry_run:
                    _mark_running(settings, previous, started, "landing push")
                    pushed = _push_landed(settings, database, run, started, errors)
                due = [
                    share
                    for share in settings.shares
                    if force_sync
                    or _sync_due(settings, shares.setdefault(share.name, {}), started)
                ]
                if due and not settings.dry_run and client_running():
                    errors.append(client)
                    due = []
                if due:
                    _mark_running(settings, previous, started, "moves between shares")
                    moves = _move_between_shares(settings, database, run, started)
                for share in due:
                    if not settings.dry_run and client_running():
                        errors.append(client)
                        break
                    _mark_running(settings, previous, started, f"sync {share.name}")
                    _sync(
                        settings,
                        database,
                        share,
                        started,
                        (run, list_json),
                        shares.setdefault(share.name, {}),
                        report_dir,
                    )
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
        errors.append(f"push stopped: {type(exc).__name__}: {exc}")
    errors += [f"{name}: {r['error']}" for name, r in shares.items() if r.get("error")]
    return finish_run(
        settings.state_file,
        previous,
        started=started,
        errors=errors,
        fields={
            "dry_run": settings.dry_run,
            "pushed_files": pushed,
            "shares": shares,
            "share_moves": moves,
        },
        write=not settings.dry_run,
    )


def _mark_running(
    settings: PushSettings, previous: Mapping[str, Any], started: datetime, phase: str
) -> None:
    """Write the last run's state with this run's process, start, and phase in ``running``.

    The end of the run writes a new state without ``running``. The first run has no state to
    keep, so it writes none.
    """

    if not previous:
        return
    running = {"pid": os.getpid(), "started_at": started.isoformat(), "phase": phase}
    write_json_object_atomically(
        settings.state_file,
        {**previous, "running": running},
        parent_mode=0o700,
        file_mode=0o600,
    )


def _move_between_shares(
    settings: PushSettings,
    database: sqlite3.Connection,
    run: RunCommand,
    started: datetime,
) -> dict[str, Any]:
    """Move on the server each file that the Mac moved from one share to another.

    Each batch runs ``rclone move`` from one server folder to another with
    ``--ignore-existing``, so a move never replaces a server file. A file that does not move
    stays for the syncs: the target share uploads it, and the source share holds its old copy.
    So a failed or partial pass loses nothing, and it fails no run.

    Returns:
        The pass time, and the number of planned and moved files. ``error`` names the first
        failed batch, or why the pass made no plan. ``refused`` gives the first 20 file and
        folder names in the trees that the server refuses, which no sync or copy sends, and
        ``refused_count`` counts them.
    """

    result: dict[str, Any] = {
        "at": started.isoformat(),
        "planned": 0,
        "moved": 0,
        "error": "",
        "refused_count": 0,
        "refused": [],
    }
    trees = [root for share in settings.shares for root in share.sources]
    if not all(_tree_ready(root) for root in trees):
        result["error"] = "a tree is missing or not mounted, so no move was planned"
        return result
    refused: set[str] = set()

    def excluded(name: str) -> bool:
        """Leave out a name that the syncs exclude, and note each name the server refuses."""

        if _REFUSED.fullmatch(name):
            refused.add(name)
        return _excluded(name)

    try:
        local = {
            share.name: nextcloud_share_moves.local_files(share.sources, excluded)
            for share in settings.shares
        }
    except OSError as exc:
        result["error"] = f"a tree could not be read, so no move was planned: {exc}"
        return result
    result.update(refused_count=len(refused), refused=sorted(refused)[:20])
    known = {share.name: _known_versions(database, share.name) for share in settings.shares}
    planned = nextcloud_share_moves.plan_moves(local, known)
    result["planned"] = len(planned)
    if settings.dry_run:
        return result
    moved: list[int] = []
    for batch in nextcloud_share_moves.move_batches(planned):
        with tempfile.TemporaryDirectory(prefix="ihv-nextcloud-push-") as temporary:
            listing = Path(temporary) / "files.txt"
            listing.write_text("".join(f"{name}\n" for name in batch.names), encoding="utf-8")
            failure = _run_logged(
                settings,
                run,
                [
                    settings.rclone,
                    "move",
                    f"{settings.remote}{batch.source}",
                    f"{settings.remote}{batch.target}",
                    "--files-from-raw",
                    str(listing),
                    "--no-traverse",
                    "--ignore-existing",
                    *_transfer_flags(),
                ],
                f"move-{batch.target.partition('/')[0]}",
                started,
                read_log=lambda log: moved.append(_count_moved(log)),
            )
        if failure and not result["error"]:
            result["error"] = f"move {batch.source} to {batch.target} failed: {failure}"
    result["moved"] = sum(moved)
    return result


def _count_moved(log: Path) -> int:
    with log.open(encoding="utf-8", errors="replace") as lines:
        return sum(1 for line in lines if MOVED.search(line))


def _excluded(name: str) -> bool:
    """Return whether the syncs leave out a file or folder of this name."""

    return bool(_REFUSED.fullmatch(name)) or any(
        fnmatchcase(name, pattern) for pattern in EXCLUDED_NAMES
    )


def _refused(path: str) -> bool:
    """Return whether the server refuses the name of a file or of one of its folders."""

    return any(_REFUSED.fullmatch(part) for part in path.split("/"))


def _open_database(settings: PushSettings) -> sqlite3.Connection:
    """Open this job's database. A dry run never creates it."""

    if settings.dry_run and not settings.database.exists():
        return sqlite3.connect(":memory:")
    settings.database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    return sqlite3.connect(settings.database)


def _push_landed(
    settings: PushSettings,
    database: sqlite3.Connection,
    run: RunCommand,
    started: datetime,
    errors: list[str],
) -> int:
    """Send the file versions landed in S3 since the push mark, one batch for each tree.

    Each landing run records its files with its own start time, and it commits one tree at
    a time. So the query reads from the mark itself, and the ``pushed`` table skips the
    versions that an earlier push already sent. The first run only sets the mark after the
    newest landed version, because the first sync of the share covers the older ones. A
    replaced server file goes to the holding folder, as in a sync.
    """

    if not settings.landing_ledger.exists():
        if _meta(database, "landing_mark_ns") is None:
            _set_meta(database, "landing_mark_ns", "0")
            database.commit()
        return 0
    with read_ledger(settings.landing_ledger) as ledger:
        if _meta(database, "landing_mark_ns") is None:
            newest = newest_recorded_ns(ledger)
            _set_meta(database, "landing_mark_ns", str(newest + 1))
            database.commit()
            return 0
        mark = int(_meta(database, "landing_mark_ns") or 0)
        rows = landed_since(ledger, mark)
    batches: dict[str, list[tuple[str, int, int, int]]] = {}
    for row in rows:
        version = (row.path, row.size, row.mtime_ns, row.recorded_at_ns)
        if not _was_pushed(database, version[:3]):
            batches.setdefault(row.root, []).append(version)
    share = settings.landing_share
    destination = f"{settings.remote}{share}"
    hold = f"{settings.remote}{settings.hold_folder}/{share}/{started:%Y%m%dT%H%M%SZ}"
    pushed = 0
    for root, versions in batches.items():
        paths = [version[0] for version in versions]
        if not _tree_ready(Path(root)):
            errors.append(f"{root}: tree missing or not mounted, so its landed files wait")
            break
        try:
            failure = _copy_files(settings, run, Path(root), paths, destination, hold, started)
        except OSError as exc:
            failure = str(exc)
        if failure:
            errors.append(f"{root}: push to {destination} failed: {failure}")
            break
        database.executemany("INSERT OR IGNORE INTO pushed VALUES (?, ?, ?, ?)", versions)
        _remember(
            database,
            share,
            ((path, size, mtime_ns // 1_000_000_000) for path, size, mtime_ns, _ in versions),
        )
        pushed += len(paths)
    else:
        if rows:
            new_mark = rows[-1].recorded_at_ns
            _set_meta(database, "landing_mark_ns", str(new_mark))
            database.execute("DELETE FROM pushed WHERE recorded_at_ns < ?", (new_mark,))
    database.commit()
    return pushed


def _was_pushed(database: sqlite3.Connection, version: Sequence[object]) -> bool:
    row = database.execute(
        "SELECT 1 FROM pushed WHERE path = ? AND size = ? AND mtime_ns = ?", tuple(version)
    ).fetchone()
    return row is not None


def _sync(
    settings: PushSettings,
    database: sqlite3.Connection,
    share: Share,
    started: datetime,
    commands: tuple[RunCommand, ListCommand],
    record: dict[str, Any],
    report_dir: Path | None,
) -> None:
    """Sync one share, and count its failed attempts in a row for the retry wait."""

    _attempt_sync(settings, database, share, started, commands, record, report_dir)
    if record["error"]:
        record["failed_attempts"] = int(record.get("failed_attempts", 0)) + 1
    else:
        record.pop("failed_attempts", None)


def _attempt_sync(
    settings: PushSettings,
    database: sqlite3.Connection,
    share: Share,
    started: datetime,
    commands: tuple[RunCommand, ListCommand],
    record: dict[str, Any],
    report_dir: Path | None,
) -> None:
    """Sync one share with holding, and update its state record.

    The record keeps the counts and the server-only files of the last attempt that read a
    report. After a failed attempt, the next report adds to the server-only list, because
    the failed sync may already have held files that later reports cannot see. A path that
    the list already has is not counted again: a sync with IO errors holds nothing, so its
    retry lists the same files. The replaced versions that the Mac never had follow the same
    rule. A successful sync sets ``last_sync_at`` and replaces the share's known paths and
    versions.
    """

    run, list_json = commands
    earlier_failed = bool(record.get("error"))
    record.update(error="", last_attempt_at=started.isoformat())
    record.pop("blocked", None)
    missing = [str(root) for root in share.sources if not _tree_ready(root)]
    if missing:
        record["error"] = f"source tree missing or not mounted: {', '.join(missing)}"
        return
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    with tempfile.TemporaryDirectory(prefix="ihv-nextcloud-push-") as temporary:
        report = (report_dir or Path(temporary)) / f"{share.name}-{stamp}.combined"
        report.parent.mkdir(parents=True, exist_ok=True)
        command = [
            settings.rclone,
            "sync",
            source_path(share.sources),
            f"{settings.remote}{share.name}",
            "--backup-dir",
            f"{settings.remote}{settings.hold_folder}/{share.name}/{stamp}",
            "--max-delete",
            str(settings.max_moves),
            "--combined",
            str(report),
            "--track-renames",
            "--track-renames-strategy",
            "modtime,leaf",
            *_transfer_flags(),
            *_exclude_flags(),
            *(["--dry-run"] if settings.dry_run else []),
        ]
        renamed: dict[str, str] = {}
        failure = _run_logged(
            settings,
            run,
            command,
            f"sync-{share.name}",
            started,
            read_log=lambda log: renamed.update(_renames(log)),
        )
        if failure:
            record["error"] = f"rclone sync failed: {failure}"
        if not report.exists():
            record["error"] = record["error"] or "rclone wrote no report"
            return
        lines = report.read_text(encoding="utf-8").splitlines()
    counts, server_only, on_mac, replaced = _read_report(
        lines, _known(database, share.name), renamed
    )
    server_replaced: list[str] = []
    record.pop("server_replaced_check_error", None)
    if replaced and not settings.dry_run:
        hold = f"{settings.remote}{settings.hold_folder}/{share.name}/{stamp}"
        versions = {path: _known_version(database, share.name, path) for path in replaced}
        server_replaced, check_error = _versions_the_mac_never_had(
            settings, list_json, hold, replaced, versions
        )
        if check_error:
            record["server_replaced_check_error"] = check_error
    merge = earlier_failed or bool(record["error"])
    for key, paths in (("server_only", server_only), ("server_replaced", server_replaced)):
        merged, count = _merged_paths(record, key, paths, merge=merge)
        record.update({key: merged[:20], f"{key}_count": count})
    record.update(
        counts=counts,
        server_replaced_hold=f"{settings.hold_folder}/{share.name}/",
        report_at=started.isoformat(),
    )
    if record["error"] and counts["held"] >= settings.max_moves:
        record["blocked"] = True
        record["error"] += (
            f"; it held {counts['held']} files, the move cap, so it waits for us"
        )
    if not record["error"] and not settings.dry_run:
        record["last_sync_at"] = started.isoformat()
        database.execute("DELETE FROM known WHERE share = ?", (share.name,))
        _remember(database, share.name, _local_versions(share.sources, on_mac))
        database.commit()


def _read_report(
    lines: Sequence[str], known: set[str], renamed: Mapping[str, str] | None = None
) -> tuple[dict[str, int], list[str], list[str], list[str]]:
    """Count an rclone ``--combined`` report and sort its paths.

    rclone marks a path only on the source with ``+``, one only on the destination with
    ``-``, and a replaced one with ``*``. A ``-`` path that no earlier sync or push saw on
    the Mac is server-only. A rename still shows its old path with ``-`` and its new path
    with ``+``. ``renamed`` maps each old path to its new path, and such a pair counts once
    as renamed, not as held and uploaded.

    Returns:
        The counts by outcome, the server-only paths, every path that the Mac has, and the
        replaced paths.
    """

    renamed = renamed or {}
    targets = set(renamed.values())
    counts = dict.fromkeys(REPORT_SIGNS.values(), 0) | {"renamed": 0}
    server_only: list[str] = []
    on_mac: list[str] = []
    replaced: list[str] = []
    for line in lines:
        sign, _, path = line.partition(" ")
        if sign not in REPORT_SIGNS:
            continue
        if sign == "-" and path in renamed:
            counts["renamed"] += 1
            continue
        if sign == "+" and path in targets:
            on_mac.append(path)
            continue
        counts[REPORT_SIGNS[sign]] += 1
        if sign == "-" and path not in known:
            server_only.append(path)
        elif sign in "=+*":
            on_mac.append(path)
        if sign == "*":
            replaced.append(path)
    return counts, server_only, on_mac, replaced


def _merged_paths(
    record: dict[str, Any], key: str, paths: list[str], *, merge: bool
) -> tuple[list[str], int]:
    """Return a share's path list and count, added to the last ones after a failure.

    A path that the last list already has is not counted again.
    """

    if not merge:
        return paths, len(paths)
    previous = list(record.get(key, []))
    carried = [path for path in previous if path not in paths]
    fresh = [path for path in paths if path not in previous]
    return carried + paths, int(record.get(f"{key}_count", 0)) + len(fresh)


def _versions_the_mac_never_had(
    settings: PushSettings,
    list_json: ListCommand,
    hold: str,
    replaced: Sequence[str],
    known: dict[str, Version | None],
) -> tuple[list[str], str]:
    """Return the replaced paths whose held server version is not the Mac's last version.

    A version is a size and a modification time in whole seconds. Nextcloud keeps whole
    seconds, so the times can differ by one second. A path with no known version counts.

    Returns:
        The paths, and an empty string. When the hold folder cannot be listed, every
        replaced path and the listing error.
    """

    command = [settings.rclone, "lsjson", hold, "--recursive", "--files-only", "--no-mimetype"]
    try:
        held = {
            str(entry["Path"]): (int(entry["Size"]), _epoch_seconds(str(entry["ModTime"])))
            for entry in json.loads(list_json(command))
        }
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError) as exc:
        return list(replaced), f"{type(exc).__name__}: {exc}"
    return [
        path for path in replaced if not _same_version(held.get(path), known.get(path))
    ], ""


def _same_version(held: tuple[int, int] | None, known: Version | None) -> bool:
    if held is None or known is None or known[0] is None or known[1] is None:
        return False
    return held[0] == known[0] and abs(held[1] - known[1]) <= 1


def _epoch_seconds(value: str) -> int:
    return int(parse_aware_rfc3339_utc(value).timestamp())


def _local_versions(
    sources: Sequence[Path], paths: Sequence[str]
) -> Iterator[tuple[str, int | None, int | None]]:
    """Yield each path with the size and whole-second time of the first tree that has it."""

    for path in paths:
        version: Version = (None, None)
        for root in sources:
            try:
                status = os.stat(root / path)
            except OSError:
                continue
            version = (status.st_size, status.st_mtime_ns // 1_000_000_000)
            break
        yield path, *version


def source_path(sources: Sequence[Path]) -> str:
    """Return the rclone source for one share: a tree, or a read-only union of trees.

    The union lists the files of every tree. For a path in more than one tree, it reads the
    file from the first tree that has it.
    """

    if len(sources) == 1:
        return str(sources[0])
    upstreams = " ".join(f"{root}:ro" for root in sources)
    return f":union,upstreams='{upstreams}',search_policy=ff:"


def _copy_files(
    settings: PushSettings,
    run: RunCommand,
    root: Path,
    paths: Sequence[str],
    destination: str,
    hold: str,
    started: datetime,
) -> str:
    """Copy the listed files of one tree, and return the failure, or an empty string.

    rclone refuses a filter flag next to ``--files-from-raw``, so the list leaves out the
    names that the syncs exclude and each path below a folder name that the server refuses.
    A list with no file left starts no copy.
    """

    paths = [path for path in paths if not (_excluded(Path(path).name) or _refused(path))]
    if not paths:
        return ""
    share = destination.removeprefix(settings.remote)
    with tempfile.TemporaryDirectory(prefix="ihv-nextcloud-push-") as temporary:
        listing = Path(temporary) / "files.txt"
        listing.write_text("".join(f"{path}\n" for path in paths), encoding="utf-8")
        return _run_logged(
            settings,
            run,
            [
                settings.rclone,
                "copy",
                str(root),
                destination,
                "--files-from-raw",
                str(listing),
                "--no-traverse",
                "--backup-dir",
                hold,
                *_transfer_flags(),
            ],
            f"push-{share}",
            started,
        )


def _run_logged(
    settings: PushSettings,
    run: RunCommand,
    command: Sequence[str],
    name: str,
    started: datetime,
    read_log: Callable[[Path], None] | None = None,
) -> str:
    """Run one rclone command with a debug log, and keep the log only when it fails.

    The log file takes rclone's output from the launchd log, so a failure prints its error
    lines there again. A finish of a chunked upload that times out and is retried shows
    only in the debug lines. ``read_log`` reads the log of a passed or failed command
    before the log goes away.

    Returns:
        An empty string, or the failure and the path of the kept log.
    """

    with tempfile.TemporaryDirectory(prefix="ihv-nextcloud-push-log-") as temporary:
        log = Path(temporary) / "rclone.log"
        try:
            run([*command, "--log-file", str(log), "--log-level", "DEBUG"])
        except (subprocess.CalledProcessError, OSError) as exc:
            if not log.is_file():
                return str(exc)
            if read_log:
                read_log(log)
            try:
                kept = _keep_log(settings, log, name, started)
            except OSError as keep_error:
                return f"{exc}; rclone log not kept: {keep_error}"
            return f"{exc}; rclone log kept at {kept}"
        if read_log and log.is_file():
            read_log(log)
    return ""


def _renames(log: Path) -> dict[str, str]:
    """Return the old and new path of each rename in an rclone log."""

    renamed: dict[str, str] = {}
    with log.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            match = RENAMED.search(line.rstrip("\n"))
            if match:
                renamed[_go_unquote(match["old"])] = match["new"]
    return renamed


def _go_unquote(quoted: str) -> str:
    """Return a path that rclone logged in Go quotes, which JSON reads for usual paths."""

    try:
        return str(json.loads(quoted))
    except ValueError:
        return quoted[1:-1]


def _keep_log(settings: PushSettings, log: Path, name: str, started: datetime) -> Path:
    """Compress a failed command's log into the log folder and drop the oldest logs."""

    with log.open(encoding="utf-8", errors="replace") as lines:
        errors = [line for line in lines if " ERROR " in line]
    sys.stderr.writelines(errors[-20:])
    folder = settings.rclone_log_dir
    folder.mkdir(parents=True, exist_ok=True)
    kept = folder / f"{name}-{started:%Y%m%dT%H%M%SZ}.log.gz"
    with log.open("rb") as source, gzip.open(kept, "wb") as target:
        shutil.copyfileobj(source, target)
    logs = sorted(
        folder.glob("*.log.gz"), key=lambda path: (path.stat().st_mtime_ns, path.name)
    )
    for old in logs[: max(len(logs) - settings.kept_rclone_logs, 0)]:
        old.unlink()
    return kept


def _transfer_flags() -> list[str]:
    """Return the flags of each rclone transfer. A listed transfer takes no filter flag."""

    flags = ["--retries", "1", "--transfers", "4", "--checkers", "8"]
    flags += ["--timeout", RCLONE_TIMEOUT]
    flags += ["--stats", "1m", "--stats-log-level", "NOTICE"]
    return flags


def _exclude_flags() -> list[str]:
    """Return the filters of a sync.

    rclone refuses them next to ``--files-from-raw``, so each listed copy or move leaves the
    excluded names out of its list.
    """

    patterns = (*EXCLUDES, *REFUSED_EXCLUDES)
    return [flag for pattern in patterns for flag in ("--exclude", pattern)]


def _tree_ready(root: Path) -> bool:
    """Return whether a tree is a folder on a mounted volume, so a sync cannot see it empty."""

    if not root.is_dir():
        return False
    parts = root.parts
    if len(parts) > 2 and parts[1] == "Volumes":
        return os.path.ismount(Path(*parts[:3]))
    return True


def _sync_due(settings: PushSettings, record: dict[str, Any], now: datetime) -> bool:
    """Return whether a share is due: not blocked, and one wait after its last attempt.

    The wait is the sync interval, or after failed attempts the retry interval doubled for
    each failure after the first, up to the sync interval.
    """

    if record.get("blocked"):
        return False
    last = record.get("last_attempt_at") or record.get("last_sync_at")
    try:
        last_at = parse_aware_rfc3339_utc(str(last))
    except ValueError:
        return True
    wait = settings.sync_interval_seconds
    failures = int(record.get("failed_attempts", 0))
    if failures:
        wait = min(wait, settings.retry_interval_seconds * 2 ** min(failures - 1, 32))
    return (now - last_at).total_seconds() >= wait


def _ensure_schema(database: sqlite3.Connection) -> None:
    database.execute(
        "CREATE TABLE IF NOT EXISTS known (share TEXT NOT NULL, path TEXT NOT NULL, "
        "size INTEGER, mtime_s INTEGER, PRIMARY KEY (share, path)) WITHOUT ROWID"
    )
    columns = {row[1] for row in database.execute("PRAGMA table_info(known)")}
    for column in ("size", "mtime_s"):
        if column not in columns:
            database.execute(f"ALTER TABLE known ADD COLUMN {column} INTEGER")
    database.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    database.execute(
        "CREATE TABLE IF NOT EXISTS pushed (path TEXT NOT NULL, size INTEGER NOT NULL, "
        "mtime_ns INTEGER NOT NULL, recorded_at_ns INTEGER NOT NULL, "
        "PRIMARY KEY (path, size, mtime_ns)) WITHOUT ROWID"
    )


def _known(database: sqlite3.Connection, share: str) -> set[str]:
    return {
        path
        for (path,) in database.execute("SELECT path FROM known WHERE share = ?", (share,))
    }


def _known_versions(
    database: sqlite3.Connection, share: str
) -> dict[str, nextcloud_share_moves.Version]:
    """Return each path that the share had at its last sync, with a recorded size and time."""

    return {
        path: (size, seconds)
        for path, size, seconds in database.execute(
            "SELECT path, size, mtime_s FROM known WHERE share = ? "
            "AND size IS NOT NULL AND mtime_s IS NOT NULL",
            (share,),
        )
    }


def _known_version(database: sqlite3.Connection, share: str, path: str) -> Version | None:
    row = database.execute(
        "SELECT size, mtime_s FROM known WHERE share = ? AND path = ?", (share, path)
    ).fetchone()
    return None if row is None else (row[0], row[1])


def _remember(
    database: sqlite3.Connection,
    share: str,
    versions: Iterable[tuple[str, int | None, int | None]],
) -> None:
    database.executemany(
        "INSERT INTO known (share, path, size, mtime_s) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (share, path) DO UPDATE SET size = excluded.size, "
        "mtime_s = excluded.mtime_s",
        ((share, *version) for version in versions),
    )


def _meta(database: sqlite3.Connection, key: str) -> str | None:
    row = database.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else str(row[0])


def _set_meta(database: sqlite3.Connection, key: str, value: str) -> None:
    database.execute(
        "INSERT INTO meta VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _moves(value: str) -> int:
    moves = int(value)
    if moves < 0:
        raise argparse.ArgumentTypeError("--max-moves must be 0 or more")
    return moves


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the wrapper's arguments."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--remote", required=True)
    parser.add_argument(
        "--share",
        nargs="+",
        action="append",
        metavar="NAME_THEN_TREES",
        required=True,
        help="Share name, then its local trees. A path in two trees comes from the first.",
    )
    parser.add_argument("--max-moves", type=_moves, default=PushSettings.max_moves)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--sync-now", action="store_true")
    parser.add_argument("--report-dir", type=Path)
    parser.add_argument("--rclone", default="rclone")
    args = parser.parse_args(argv)
    for name, *trees in args.share:
        if not trees:
            parser.error(f"--share {name} needs at least one tree")
    return args


def settings_from(args: argparse.Namespace) -> PushSettings:
    """Build push settings from parsed arguments."""

    return PushSettings(
        shares=tuple(
            Share(name=name, sources=tuple(Path(tree) for tree in trees))
            for name, *trees in args.share
        ),
        remote=args.remote,
        max_moves=args.max_moves,
        dry_run=args.dry_run,
        rclone=args.rclone,
    )


def summary(state: dict[str, Any]) -> str:
    """Return a one-line summary of a run's state."""

    parts = [f"nextcloud push {state['status']}", f"pushed={state['pushed_files']}"]
    if state["dry_run"]:
        parts[0] += " (dry run)"
    for name, record in state["shares"].items():
        counts = " ".join(f"{key}={value}" for key, value in record.get("counts", {}).items())
        parts.append(
            f"{name}[{counts} server_only={record.get('server_only_count', 0)} "
            f"server_replaced={record.get('server_replaced_count', 0)}]"
        )
    refused = int(dict(state.get("share_moves") or {}).get("refused_count") or 0)
    if refused:
        parts.append(f"refused={refused}")
    if state["reason"]:
        parts.append(state["reason"])
    return " ".join(parts)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one push. Return 1 when it fails, so launchd records the exit code."""

    args = parse_args(argv)
    state = run_push(settings_from(args), force_sync=args.sync_now, report_dir=args.report_dir)
    print(summary(state))
    return 1 if state["status"] == "failing" else 0


if __name__ == "__main__":
    raise SystemExit(main())
