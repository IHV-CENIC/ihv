"""Report stale content in ``tmp/`` and plan or apply its guarded deletion.

``tmp/`` holds local task records, logs, captures, caches, and copies of the repository, as
[dev/TEMPORARY_FILES.md](../TEMPORARY_FILES.md) says. It grows with each task. This command
sorts its content into units and classes, so that a cleanup reads the same facts each time. It
follows our [rules for deleting data](../../storage/README.md#deleting-data).

Each of these is a unit:

- a task folder ``tmp/tasks/<area>/<task>``, where the area is a top-level folder of the
  repository, or ``yolo``, the old name of ``vision``
- any other entry directly under ``tmp/tasks/``
- an evidence folder below ``tmp/ihv-health-evidence/``
- any other entry directly under ``tmp/``

Each unit gets the first class that applies:

- ``active``: a file changed in the last ``--min-age-days`` days.
- ``media``: it holds a capture-like file, such as a DJI file name, a video, a raw image, or
  a sidecar. Our rule is that no cleanup removes the last copy of a capture, so the plan never
  lists it. We check each such unit by hand.
- ``cited``: a file other than a CHANGELOG names a path in it.
- ``history``: only a CHANGELOG names a path in it.
- ``stale``: nothing names a path in it.

Tracked files name paths, and so do the Markdown files of each ``--cite-dir`` folder and of
the agent memory folder of the checkout. A link to a commit on the Git host, such as
``/-/blob/<commit>/tmp/...``, does not count. Records, scripts, and settings in ``tmp/`` and in
the session scratchpads name paths too, with a ``tmp/`` path or a relative Markdown link. Such
a name counts only while the plan keeps its file, and only for a path outside its own unit. So
stale units that name each other do not keep each other. A Markdown copy or draft of a TODO or
CHANGELOG file names nothing, because the tracked file is the authority. The report names no
path for later runs.

The change time of a file is the newer of its content change and its status change. A copy
that keeps old times, such as ``cp -p`` or ``rsync -a``, still sets the status change time.
Each file counts, also in caches and in copies of a repository, but not inside ``.git``.

Two kinds of change do not make a unit active. Operating system files, such as ``.DS_Store``,
change when a file browser opens a folder. A bulk rewrite, such as a formatter run over all
task records, changes the content of old files of many units in the same minute. A minute in
which the content of old files of ``BULK_UNITS`` or more units changed is a bulk rewrite. A
file that was made in the minute of its last change is new, and it always counts. So does a
status change without a content change, such as the arrival of a copy that keeps old times.

Caches that a tool can make again, such as ``node_modules`` and ``.venv``, count toward the
cache size. A folder with a ``.git`` entry, or a bare repository, counts toward the copy size.
A copy with work keeps its unit out of the plan. Work is an uncommitted change, a stash, or a
commit that no branch or remote holds. A lock on a worktree, a linked worktree of a clone, and
a bare repository are work too. So is an untracked or ignored file, unless it is a cache, a
link, or an operating system file.

The plan lists each stale unit whole. For a history unit, it lists each file and folder that
holds no cited file, except the Markdown files at the unit's top level. CHANGELOG links to the
unit then still open. ``--include-scratchpads`` adds each session folder that did not change
for ``--min-age-days`` days, and for ``SCRATCHPAD_MIN_DAYS`` days at least. A session folder
is a folder below the scratchpad root that holds a ``scratchpad`` folder. It stays out when it
holds a capture-like file or a copy with work, or a file names it.

The plan records the repository root, and each entry names its size and count of files. Each
entry also names the copies that stay after its deletion, and the Git records of the worktrees
in it, which apply removes too. A capture-like file never enters the plan, so an entry with no
copy that stays holds only records, logs, and outputs of a task.

The plan step prints the SHA-256 sum of the plan file. ``--apply`` takes the plan and that sum
in ``--approve``, so it deletes only the plan that we approved. It checks each entry again, and
deletes the entry only when each check passes:

- The plan is a plan of this checkout.
- The path is a normal path below ``tmp/``, or a session folder directly below the scratchpad
  root of the plan.
- No link is on the way to it, and Git tracks no file in it.
- No file names a path in it, and no file other than a CHANGELOG names a path in its unit. A
  file that changed after the plan names paths even inside the plan. Apply reads the names
  again after each ``INDEX_SECONDS`` seconds.
- No file in its unit changed after the plan was made.
- It holds no capture-like file and no copy with work, and the same worktrees as in the plan.
- Its count of files, its size, and its newest change are the same as in the plan. A last look
  just before the deletion checks them again.
- A session folder did not change in the last ``SCRATCHPAD_MIN_DAYS`` days.

Apply prints each result when it is known. It stops at the first entry that fails a check or
meets an error, and marks the later entries as not reached. After it deletes a path, it removes
the Git record of each worktree in the path with ``git worktree remove``, which acts on that
one record. A record that stays is an error. Apply changes nothing else outside the plan.

Run it from the repository root::

    python3 -m dev.tools.tmp_audit --plan tmp/cleanup-plan.json
    python3 -m dev.tools.tmp_audit --apply tmp/cleanup-plan.json --approve SHA256

The first command prints the report, writes the plan, and prints its sum. Git cannot restore
an untracked file. Read the plan and get our approval for it before the second command.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
import time
from typing import TypedDict
from urllib.parse import unquote

DAY = 86400
GIB = 1024**3
BULK_UNITS = 20
SCRATCHPAD_MIN_DAYS = 7
REPORT_LIMIT = 15
TEXT_LIMIT = 1024**2
# Areas whose repository folder moved: yolo/ became vision/ on December 12.
MOVED_AREAS = frozenset({"yolo"})
CACHE_NAMES = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        "site-packages",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "uv-cache",
        "pip-cache",
        ".cache",
        "go-toolchain",
    }
)
SYSTEM_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini", ".localized", "Icon\r"})
CODE_SUFFIXES = frozenset({".py", ".sh", ".mjs", ".js", ".ts", ".sql"})
# Records, scripts, and settings name the paths that a task needs. Data and logs do not count.
NAMING_SUFFIXES = CODE_SUFFIXES | {".md", ".yaml", ".yml", ".toml"}
# Markdown copies and drafts of TODO and CHANGELOG files, such as CHANGELOG.before.md.
# They repeat the names of the tracked files, which are the authority.
RECORD_COPY = re.compile(r"(^|[^a-z])(todo|changelog)([^a-z]|$)", re.IGNORECASE)
MEDIA = re.compile(
    r"^(DJI|IMG|VID|GOPR)_?\d+"
    r"|\.(dng|insv|insp|lrf|lrv|srt|mp4|m4v|mov|avi|mkv|mts|360|osv|heic|heif"
    r"|arw|cr2|cr3|nef|orf|rw2|raf)$",
    re.IGNORECASE,
)
# Also a POSIX extended expression, for git grep. Group 1 is the commit link part.
MENTION = re.compile(r"(-/(blob|tree)/[0-9a-f]{7,40}/)?tmp/[A-Za-z0-9._@%+=:,~/-]+")
LINK = re.compile(r"\]\(<?([^)<>\s]+)>?\)")
LINE_SUFFIX = re.compile(r"(:\d+)+$")
# The first line of the report, so that a saved report names no path for later runs.
REPORT_MARK = "<!-- tmp_audit report -->"
PLAN_KEYS = ("root", "created", "min_age_days", "cite_dirs", "scratch_base", "entries")
# Apply reads the names again after this many seconds, so a new name counts soon.
INDEX_SECONDS = 60
KINDS = ("active", "media", "cited", "history", "stale")


class Entry(TypedDict):
    """One path of the deletion plan, with the facts that apply compares again.

    Attributes:
        path: Path to delete, relative to the repository root, or a session folder.
        unit: Unit or session folder that holds the path.
        bytes: Size of all files.
        files: Count of files and links outside ``.git`` folders.
        code_files: Count of scripts outside caches and copies.
        latest: Newest change time of a file or folder outside ``.git`` folders.
        reason: Why the plan lists the path.
        copies_left: Copies that stay after the deletion. Empty when the plan knows of none.
        worktree_records: Worktrees in the path whose Git record apply removes too.
    """

    path: str
    unit: str
    bytes: int
    files: int
    code_files: int
    latest: float
    reason: str
    copies_left: list[str]
    worktree_records: list[str]


class AuditError(Exception):
    """Git cannot answer a question that the audit needs."""


@dataclass
class Facts:
    """What one walk of a path finds.

    Attributes:
        size: Size of all files, ``.git`` folders included.
        cache_size: Size of reproducible caches.
        copy_size: Size of repository copies.
        files: Count of files and links outside ``.git`` folders.
        code_files: Count of scripts outside caches and copies.
        latest: Newest change time of a file or folder outside ``.git`` folders.
        counted_latest: Newest change time that always counts as work: of a new file, or of a
            status change without a content change, such as the arrival of a copy.
        old_minutes: Newest content change time of an old file in each minute, by minute
            number. Operating system files are left out.
        media: Whether a capture-like file is anywhere outside ``.git`` folders.
        copies: Repository copies: folders with a ``.git`` entry, and bare repositories.
    """

    size: int = 0
    cache_size: int = 0
    copy_size: int = 0
    files: int = 0
    code_files: int = 0
    latest: float = 0.0
    counted_latest: float = 0.0
    old_minutes: dict[int, float] = field(default_factory=dict)
    media: bool = False
    copies: list[Path] = field(default_factory=list)

    def add_size(self, size: int, part: str) -> None:
        """Count the size of a file in the ``work``, ``cache``, or ``copy`` part of a unit."""

        self.size += size
        if part == "cache":
            self.cache_size += size
        elif part == "copy":
            self.copy_size += size

    def add_file(self, name: str, info: os.stat_result, part: str) -> None:
        """Count one file or link of the ``work``, ``cache``, or ``copy`` part of a unit."""

        changed = changed_time(info)
        self.files += 1
        self.add_size(info.st_size, part)
        self.latest = max(self.latest, changed)
        self.media = self.media or bool(MEDIA.search(name))
        if part == "work" and PurePosixPath(name).suffix in CODE_SUFFIXES:
            self.code_files += 1
        if is_system_file(name):
            return
        minute = int(changed // 60)
        if is_new(info) or int(info.st_mtime // 60) != minute:
            self.counted_latest = max(self.counted_latest, changed)
        else:
            self.old_minutes[minute] = max(self.old_minutes.get(minute, 0.0), changed)

    def last_work(self, bulk: Collection[int] = ()) -> float:
        """Return the newest change of a file, without the old files of bulk minutes."""

        old = (stamp for minute, stamp in self.old_minutes.items() if minute not in bulk)
        return max(self.counted_latest, max(old, default=0.0))


@dataclass(frozen=True)
class Unit:
    """One unit of ``tmp/`` and the facts that decide its class.

    Attributes:
        path: Path relative to the repository root.
        kind: Class, one of ``KINDS``.
        size: Size of all files.
        cache_size: Size of reproducible caches.
        copy_size: Size of repository copies.
        files: Count of files and links outside ``.git`` folders.
        code_files: Count of scripts outside caches and copies.
        latest: Newest change time of any file or folder.
        citations: Files that name a path in the unit, CHANGELOG files included.
        cited_paths: Paths in the unit that a file names.
        risks: Copies in the unit with work that a deletion would lose, with the reason.
    """

    path: str
    kind: str
    size: int
    cache_size: int
    copy_size: int
    files: int
    code_files: int
    latest: float
    citations: tuple[str, ...]
    cited_paths: tuple[str, ...]
    risks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Scratchpad:
    """One session folder below the scratchpad root.

    Attributes:
        path: Session folder.
        size: Size of all files.
        files: Count of files and links outside ``.git`` folders.
        code_files: Count of scripts outside caches and copies.
        latest: Newest change time of any file or folder.
        age_days: Days since that change.
        held: Reasons that keep the folder out of the plan, such as a copy with work.
    """

    path: Path
    size: int
    files: int
    code_files: int
    latest: float
    age_days: float
    held: tuple[str, ...] = ()

    def due(self, days: float | None) -> bool:
        """Return whether the plan lists the folder: old enough, and nothing holds it."""

        return days is not None and self.age_days >= days and not self.held


@dataclass(frozen=True)
class Note:
    """A path that a record, script, or setting in ``tmp/`` or in a scratchpad names.

    Attributes:
        path: Named path, in the form that ``mentions`` gives.
        source: Naming file, in the form of a plan entry: relative to the root below ``tmp/``,
            or absolute in a scratchpad.
        owner: Unit or session folder of the naming file, in the form of ``path``.
    """

    path: str
    source: str
    owner: str


@dataclass(frozen=True)
class Index:
    """Each named path and each folder above it, to look up a folder at once.

    Attributes:
        named: Each named path and each folder above it.
        recorded: The same, for the paths that a file other than a CHANGELOG names.
    """

    named: frozenset[str]
    recorded: frozenset[str]

    @classmethod
    def of(cls, named: Mapping[str, set[str]]) -> Index:
        """Return the index of a map from named paths to the files that name them."""

        every: set[str] = set()
        recorded: set[str] = set()
        for path, sources in named.items():
            line = lineage(path)
            every.update(line)
            if outside_changelog(sources):
                recorded.update(line)
        return cls(frozenset(every), frozenset(recorded))


@dataclass(frozen=True)
class Survey:
    """The classes of one audit.

    Attributes:
        units: Units of ``tmp/`` in name order.
        pads: Session folders below the scratchpad root.
        named: Named paths with the files that name them, which decided the classes.
    """

    units: list[Unit]
    pads: list[Scratchpad]
    named: dict[str, set[str]]


def git(root: Path, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    """Run Git in a repository and return its standard output.

    Args:
        root: Repository or repository copy.
        *args: Git arguments.
        ok: Exit statuses that are answers, such as 1 for ``git grep`` without a match.

    Returns:
        The standard output.

    Raises:
        AuditError: Git exits with another status, so its output is not an answer.
    """

    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if result.returncode not in ok:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise AuditError(f"git {' '.join(args)}: {detail}")
    return result.stdout


def within(path: str, folder: str) -> bool:
    """Return whether a path is a folder or lies below it."""

    return path == folder or path.startswith(folder + "/")


def lineage(path: str) -> list[str]:
    """Return a path and each folder above it."""

    pure = PurePosixPath(path)
    return [str(pure), *(str(parent) for parent in pure.parents)]


def outside_changelog(sources: Iterable[str]) -> bool:
    """Return whether a file other than a CHANGELOG, which records the past, is a source."""

    return any(
        not PurePosixPath(source).name.upper().startswith("CHANGELOG") for source in sources
    )


def is_system_file(name: str) -> bool:
    """Return whether a file name belongs to the operating system, not to a task."""

    return name in SYSTEM_NAMES or name.startswith("._")


def is_folder(path: Path) -> bool:
    """Return whether a path is a folder and not a link."""

    return path.is_dir() and not path.is_symlink()


def is_copy(names: Collection[str]) -> bool:
    """Return whether a folder with these entries is a repository copy or a bare repository."""

    return ".git" in names or {"HEAD", "objects", "refs"} <= set(names)


def changed_time(info: os.stat_result) -> float:
    """Return the newer of the content change and the status change of a file.

    A copy that keeps the old times of a file, such as ``cp -p`` or ``rsync -a``, still sets
    its status change time.
    """

    return max(info.st_mtime, info.st_ctime)


def is_new(info: os.stat_result) -> bool:
    """Return whether a file was made in the minute of its last change.

    A file without a birth time, as on most Linux file systems, counts as new.
    """

    birth = getattr(info, "st_birthtime", None)
    return birth is None or birth >= changed_time(info) - 60


def areas(root: Path) -> frozenset[str]:
    """Return the area names: the top-level folders of the repository, and moved areas."""

    names = git(root, "ls-tree", "-z", "-d", "--name-only", "HEAD").split("\0")
    return frozenset(name for name in names if name) | MOVED_AREAS


def unit_paths(root: Path) -> Iterator[Path]:
    """Yield each unit of ``tmp/`` in name order."""

    scratch = root / "tmp"
    if not is_folder(scratch):
        return
    owners = areas(root)
    for path in sorted(scratch.iterdir()):
        if path.name == "tasks" and is_folder(path):
            for child in sorted(path.iterdir()):
                if child.name in owners and is_folder(child):
                    yield from sorted(child.iterdir())
                else:
                    yield child
        elif path.name == "ihv-health-evidence" and is_folder(path):
            yield from sorted(path.iterdir())
        else:
            yield path


def is_session(path: Path) -> bool:
    """Return whether a path is a session folder: a folder with a ``scratchpad`` folder.

    A link is not a session folder, so a link to a home folder never enters the plan.
    """

    return is_folder(path) and is_folder(path / "scratchpad")


def session_paths(base: Path) -> list[Path]:
    """Return the session folders below a scratchpad root, or none when it is gone."""

    if not is_folder(base):
        return []
    return sorted(path for path in base.iterdir() if is_session(path))


def scratch_key(path: Path) -> str | None:
    """Return the part of a scratchpad path that a ``tmp/`` mention can name, or ``None``."""

    text = path.as_posix()
    index = text.find("/tmp/")
    return text[index + 1 :] if index >= 0 else None


def normal_mention(text: str) -> str | None:
    """Return the local path of a ``tmp/`` mention, or ``None`` for a link to a commit.

    A line number after a colon, such as ``run.py:12``, and URL escapes, such as ``%20``, are
    not part of the path.
    """

    match = MENTION.match(text)
    if match is None or match.group(1):
        return None
    named = LINE_SUFFIX.sub("", unquote(match.group(0)).rstrip(".,:;")).rstrip(".,:;/")
    return posixpath.normpath(named)


def mentions(root: Path, extra_dirs: Sequence[Path] = ()) -> dict[str, set[str]]:
    """Return each ``tmp/`` path that a tracked file names, with the naming files.

    Args:
        root: Repository root.
        extra_dirs: Folders of more Markdown files to read, such as an agent memory folder.

    Returns:
        A map from each named path to the files that name it.
    """

    output = git(root, "grep", "-I", "--null", "-o", "-E", MENTION.pattern, ok=(0, 1))
    pairs = [line.split("\0", 1) for line in output.splitlines() if "\0" in line]
    for folder in extra_dirs:
        for path in sorted(folder.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            pairs += [[str(path), match.group(0)] for match in MENTION.finditer(text)]
    found: dict[str, set[str]] = {}
    for source, text in pairs:
        named = normal_mention(text)
        if named is not None:
            found.setdefault(named, set()).add(source)
    return found


def is_naming_file(path: Path) -> bool:
    """Return whether a file is a small record, script, or setting of its own.

    A link, and a Markdown copy or draft of a TODO or CHANGELOG file, are not records.
    """

    if (
        path.suffix not in NAMING_SUFFIXES
        or path.is_symlink()
        or (path.suffix == ".md" and RECORD_COPY.search(path.name))
    ):
        return False
    try:
        return path.stat().st_size <= TEXT_LIMIT
    except OSError:
        return False


def naming_files(path: Path) -> Iterator[Path]:
    """Yield the small records, scripts, and settings of a unit, outside caches and copies."""

    if path.is_symlink():
        return
    if not path.is_dir():
        if is_naming_file(path):
            yield path
        return
    for folder, dirs, files in os.walk(path):
        if is_copy([*dirs, *files]):
            dirs[:] = []
            continue
        dirs[:] = [name for name in dirs if name not in CACHE_NAMES]
        yield from (
            Path(folder) / name for name in files if is_naming_file(Path(folder) / name)
        )


def local_name(path: Path, root: Path, scratch_base: Path | None) -> str | None:
    """Return the name of a path below ``tmp/`` or in a scratchpad, or ``None``."""

    absolute = posixpath.normpath(path.as_posix())
    prefix = root.as_posix() + "/"
    if absolute.startswith(prefix + "tmp/"):
        return absolute[len(prefix) :]
    if scratch_base is not None and within(absolute, scratch_base.as_posix()):
        return scratch_key(Path(absolute))
    return None


def named_in(path: Path, root: Path, scratch_base: Path | None) -> set[str]:
    """Return the paths that a file names with ``tmp/`` mentions or relative Markdown links.

    Args:
        path: Record, script, or setting.
        root: Repository root.
        scratch_base: Scratchpad root, whose session folders a link can name.

    Returns:
        The named paths, in the form that ``mentions`` gives. A saved report names none.
    """

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    if text.startswith(REPORT_MARK):
        return set()
    found = {normal_mention(match.group(0)) for match in MENTION.finditer(text)}
    if path.suffix == ".md":
        for match in LINK.finditer(text):
            target = unquote(match.group(1).split("#", 1)[0].split("?", 1)[0])
            if target and ":" not in target:
                found.add(local_name(path.parent / target, root, scratch_base))
    return {name for name in found if name}


def notes(
    root: Path, units: Iterable[Path], sessions: Iterable[Path], scratch_base: Path | None
) -> list[Note]:
    """Return the paths that the records, scripts, and settings of units and sessions name.

    A name of a path in the file's own unit or session folder does not count.

    Args:
        root: Repository root.
        units: Units of ``tmp/``.
        sessions: Session folders below the scratchpad root.
        scratch_base: Scratchpad root.

    Returns:
        One note for each named path and naming file.
    """

    owners = [(unit, unit.relative_to(root).as_posix()) for unit in units]
    owners += [(session, scratch_key(session) or session.as_posix()) for session in sessions]
    found: list[Note] = []
    for folder, owner in owners:
        for file in naming_files(folder):
            source = local_name(file, root, None) or file.as_posix()
            found += [
                Note(name, source, owner)
                for name in named_in(file, root, scratch_base)
                if not within(name, owner)
            ]
    return found


def cited(
    tracked: Mapping[str, set[str]],
    found: Iterable[Note],
    planned: Collection[str],
    fresh: Collection[str] = frozenset(),
) -> dict[str, set[str]]:
    """Return the tracked names and the notes of the files that the plan keeps.

    Args:
        tracked: Names from tracked files and note folders.
        found: Names from records, scripts, and settings in ``tmp/`` and in the scratchpads.
        planned: Paths that the plan deletes.
        fresh: Naming files that changed after the plan. Their names count, also in the plan.

    Returns:
        A map from each named path to the files that name it.
    """

    named = {path: set(sources) for path, sources in tracked.items()}
    for note in found:
        if note.source in fresh or not any(
            folder in planned for folder in lineage(note.source)
        ):
            named.setdefault(note.path, set()).add(note.source)
    return named


def walk(path: Path) -> Facts:
    """Return the facts of a file, or of each file and folder below a folder.

    The walk follows no link. Files inside a ``.git`` folder count only toward the size.
    """

    facts = Facts()
    info = path.lstat()
    if path.is_symlink() or not path.is_dir():
        facts.add_file(path.name, info, "work")
        return facts
    facts.latest = changed_time(info)
    stack = [(path, "work")]
    while stack:
        folder, part = stack.pop()
        try:
            with os.scandir(folder) as found:
                entries = list(found)
        except OSError:
            continue
        if part != "copy" and is_copy([entry.name for entry in entries]):
            facts.copies.append(folder)
            part = "copy"
        for entry in entries:
            try:
                stat = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not entry.is_dir(follow_symlinks=False):
                facts.add_file(entry.name, stat, part)
            elif entry.name == ".git":
                facts.add_size(folder_size(Path(entry.path)), part)
            else:
                facts.latest = max(facts.latest, changed_time(stat))
                inner = "cache" if part == "work" and entry.name in CACHE_NAMES else part
                stack.append((Path(entry.path), inner))
    return facts


def folder_size(path: Path) -> int:
    """Return the size of all files below a folder, without following links."""

    size = 0
    for folder, _dirs, files in os.walk(path):
        for name in files:
            try:
                size += (Path(folder) / name).lstat().st_size
            except OSError:
                continue
    return size


def copy_risk(folder: Path) -> str | None:
    """Return the work that a deletion of a repository copy would lose, or ``None``.

    An untracked or ignored link, cache, or operating system file is not work. A link such as
    ``node_modules`` to the main checkout is an example. The status check takes no lock, so
    it changes no file in the copy.

    Args:
        folder: Folder with a ``.git`` entry, or a bare repository.

    Returns:
        The reason, or ``None`` when Git holds all of the copy's work elsewhere.
    """

    marker = folder / ".git"
    if not marker.exists():
        return "a bare repository"
    try:
        status = git(folder, "--no-optional-locks", "status", "--porcelain", "-z", "--ignored")
        for record in status.split("\0"):
            if not record:
                continue
            code, name = record[:2], record[3:].rstrip("/")
            if code not in ("??", "!!"):
                return "uncommitted changes"
            parts = PurePosixPath(name).parts
            if (
                (folder / name).is_symlink()
                or CACHE_NAMES.intersection(parts)
                or is_system_file(parts[-1])
            ):
                continue
            return (
                "untracked files" if code == "??" else "ignored files that Git does not hold"
            )
        head = git(folder, "rev-parse", "--verify", "--quiet", "HEAD", ok=(0, 1)).strip()
        holders = ("refs/heads", "refs/remotes")
        if head and not git(folder, "for-each-ref", "--count=1", "--contains", head, *holders):
            return "a commit that no branch holds"
        if marker.is_file():
            admin = Path(git(folder, "rev-parse", "--absolute-git-dir").strip())
            if (admin / "locked").exists():
                return "a locked worktree"
        else:
            if git(folder, "rev-list", "-n", "1", "--branches", "--not", "--remotes").strip():
                return "commits that no remote holds"
            if git(folder, "stash", "list").strip():
                return "a stash"
            if any((marker / "worktrees").glob("*")):
                return "linked worktrees"
    except AuditError:
        return "Git cannot read it"
    return None


def worktree_common(folder: Path) -> Path | None:
    """Return the shared Git folder of a linked worktree, or ``None`` for another folder."""

    if not (folder / ".git").is_file():
        return None
    try:
        common = git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    except AuditError:
        return None
    return Path(common.strip())


def drop_records(records: Iterable[tuple[Path, Path]]) -> list[str]:
    """Remove the Git record of each deleted worktree, and return the records that stay.

    ``git worktree remove`` acts on the record of one worktree, unlike ``git worktree prune``.
    A record whose shared Git folder went with the deletion needs nothing.

    Args:
        records: Shared Git folder and path of each deleted worktree.

    Returns:
        Each worktree path whose record stays, with the error.
    """

    stays = []
    for common, path in records:
        if not common.is_dir():
            continue
        result = subprocess.run(
            ["git", "--git-dir", str(common), "worktree", "remove", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            stays.append(f"{path}: {result.stderr.strip() or result.returncode}")
    return stays


def risks(facts: Facts, base: Path) -> tuple[str, ...]:
    """Return each copy of a walk with work at risk, relative to ``base``, with the reason."""

    found = []
    for copy in sorted(facts.copies):
        reason = copy_risk(copy)
        if reason:
            found.append(f"{copy.relative_to(base).as_posix()}: {reason}")
    return tuple(found)


def bulk_minutes(walks: Iterable[Facts]) -> set[int]:
    """Return the minutes in which old files of ``BULK_UNITS`` or more units changed."""

    counts = Counter(minute for facts in walks for minute in facts.old_minutes)
    return {minute for minute, units in counts.items() if units >= BULK_UNITS}


def by_unit(
    named: Mapping[str, set[str]], units: Collection[str]
) -> dict[str, dict[str, set[str]]]:
    """Return the named paths in each unit, with the files that name them."""

    found: dict[str, dict[str, set[str]]] = {}
    for path, sources in named.items():
        unit = next((folder for folder in lineage(path) if folder in units), None)
        if unit is not None:
            found.setdefault(unit, {})[path] = sources
    return found


def classify(
    walked: Sequence[tuple[str, Facts]],
    named: Mapping[str, set[str]],
    *,
    bulk: Collection[int],
    now: float,
    min_age_days: float,
    risks_of: Callable[[str], tuple[str, ...]],
) -> list[Unit]:
    """Return each walked unit with its class.

    Args:
        walked: Unit paths relative to the root, with their facts.
        named: Named paths with the files that name them.
        bulk: Minutes of bulk rewrites.
        now: Current time in seconds.
        min_age_days: Days without a change before a unit can be history or stale.
        risks_of: Copies with work of a unit, by unit path.

    Returns:
        The units in the order of ``walked``.
    """

    inside_of = by_unit(named, {path for path, _facts in walked})
    units = []
    for path, facts in walked:
        inside = inside_of.get(path, {})
        citations = sorted({source for sources in inside.values() for source in sources})
        if now - facts.last_work(bulk) < min_age_days * DAY:
            kind = "active"
        elif facts.media:
            kind = "media"
        elif outside_changelog(citations):
            kind = "cited"
        elif citations:
            kind = "history"
        else:
            kind = "stale"
        units.append(
            Unit(
                path=path,
                kind=kind,
                size=facts.size,
                cache_size=facts.cache_size,
                copy_size=facts.copy_size,
                files=facts.files,
                code_files=facts.code_files,
                latest=facts.latest,
                citations=tuple(citations),
                cited_paths=tuple(sorted(inside)),
                risks=risks_of(path) if kind in ("history", "stale") else (),
            )
        )
    return units


def survey(
    root: Path,
    tracked: Mapping[str, set[str]],
    *,
    now: float,
    min_age_days: float,
    scratch_base: Path | None = None,
    scratch_days: float | None = None,
) -> Survey:
    """Return the classes of the units of ``tmp/`` and of the session folders.

    The names in records, scripts, and settings count only while the plan keeps their file. So
    the survey starts from the tracked names and plans again, until no new name counts.

    Args:
        root: Repository root.
        tracked: Names from tracked files and note folders.
        now: Current time in seconds.
        min_age_days: Days without a change before a unit can be history or stale.
        scratch_base: Scratchpad root, or ``None`` for no session folders.
        scratch_days: Days without a change before the plan lists a session folder, or
            ``None`` when the plan lists none.

    Returns:
        The units, the session folders, and the names that decided their classes.
    """

    walked = [(path.relative_to(root).as_posix(), walk(path)) for path in unit_paths(root)]
    sessions: list[tuple[Path, Facts]] = []
    session_risks: dict[Path, tuple[str, ...]] = {}
    if scratch_base is not None:
        sessions = [(path, walk(path)) for path in session_paths(scratch_base)]
        session_risks = {path: risks(facts, scratch_base) for path, facts in sessions}
    bulk = bulk_minutes(facts for _path, facts in walked)
    found = notes(
        root,
        [root / path for path, _facts in walked],
        [path for path, _ in sessions],
        scratch_base,
    )
    facts_of = dict(walked)
    held: dict[str, tuple[str, ...]] = {}

    def risks_of(path: str) -> tuple[str, ...]:
        """Return the copies with work of a unit, and ask Git once for each unit."""

        if path not in held:
            held[path] = risks(facts_of[path], root)
        return held[path]

    named = {path: set(sources) for path, sources in tracked.items()}
    while True:
        units = classify(
            walked, named, bulk=bulk, now=now, min_age_days=min_age_days, risks_of=risks_of
        )
        index = Index.of(named)
        pads = [
            scratchpad_row(path, facts, session_risks[path], index, now)
            for path, facts in sessions
        ]
        planned = {path for path, _unit in plan_paths(units, root)}
        planned |= {str(pad.path) for pad in pads if pad.due(scratch_days)}
        more = cited(tracked, found, planned)
        if more == named:
            return Survey(units, pads, named)
        named = more


def scratchpad_row(
    path: Path, facts: Facts, copies: tuple[str, ...], index: Index, now: float
) -> Scratchpad:
    """Return the row of a session folder, with the reasons that hold it.

    Args:
        path: Session folder.
        facts: Facts of its walk.
        copies: Its copies with work.
        index: Named paths.
        now: Current time in seconds.

    Returns:
        The row.
    """

    held = list(copies)
    if facts.media:
        held.append("a capture-like file")
    key = scratch_key(path)
    if key and key in index.named:
        held.append("a file names it")
    return Scratchpad(
        path=path,
        size=facts.size,
        files=facts.files,
        code_files=facts.code_files,
        latest=facts.latest,
        age_days=(now - facts.latest) / DAY,
        held=tuple(held),
    )


def plan_paths(units: Iterable[Unit], root: Path) -> list[tuple[str, Unit]]:
    """Return each path that the plan deletes, with its unit.

    The plan lists stale units whole and the artifacts of history units. A unit with a
    repository copy that holds work stays out of it.
    """

    found: list[tuple[str, Unit]] = []
    for unit in units:
        if unit.risks:
            continue
        if unit.kind == "stale":
            found.append((unit.path, unit))
        elif unit.kind == "history" and is_folder(root / unit.path):
            keep = {PurePosixPath(path) for path in unit.cited_paths}
            paths = history_paths(root, root / unit.path, keep, top=True)
            found += [(path, unit) for path in paths]
    return found


def plan(units: Iterable[Unit], root: Path) -> list[Entry]:
    """Return the deletion entries for stale units and the artifacts of history units.

    Args:
        units: Surveyed units.
        root: Repository root, to list and walk the children of a history unit.

    Returns:
        The entries, in the order of the units.
    """

    return [
        entry(
            path,
            unit.path,
            walk(root / path),
            "stale unit" if path == unit.path else "history artifact",
        )
        for path, unit in plan_paths(units, root)
    ]


def history_paths(
    base: Path, folder: Path, keep: set[PurePosixPath], *, top: bool
) -> list[str]:
    """Return the children of a history folder that hold no kept file.

    Args:
        base: Repository root.
        folder: Folder whose children to list.
        keep: Named paths in the unit, relative to the root.
        top: Whether the folder is the unit, whose Markdown records stay.

    Returns:
        Each child that holds no kept path, and the paths below each child that does, relative
        to the root.
    """

    found: list[str] = []
    for child in sorted(folder.iterdir()):
        relative = PurePosixPath(child.relative_to(base).as_posix())
        if relative in keep or (top and child.suffix == ".md" and child.is_file()):
            continue
        if is_folder(child) and any(
            within(path.as_posix(), relative.as_posix()) for path in keep
        ):
            found += history_paths(base, child, keep, top=False)
            continue
        found.append(str(relative))
    return found


def entry(path: str, unit: str, facts: Facts, reason: str) -> Entry:
    """Return one plan entry, with the facts that apply compares again.

    A repository copy enters the plan only when a branch or a remote outside it holds its
    commits, so those commits are the copies that stay.

    Args:
        path: Path to delete, relative to the repository root, or a session folder.
        unit: Unit or session folder that holds the path.
        facts: Walk of the path.
        reason: Why the plan lists the path.

    Returns:
        The entry.
    """

    return {
        "path": path,
        "unit": unit,
        "bytes": facts.size,
        "files": facts.files,
        "code_files": facts.code_files,
        "latest": facts.latest,
        "reason": reason,
        "copies_left": [
            f"the commits of {copy}, on a branch or a remote outside it"
            for copy in facts.copies
        ],
        "worktree_records": worktree_records(facts),
    }


def worktree_records(facts: Facts) -> list[str]:
    """Return each worktree in a walk whose Git record lives in a shared Git folder."""

    return sorted(str(copy) for copy in facts.copies if worktree_common(copy))


def changed_after(path: Path, moment: float) -> bool:
    """Return whether a file changed after a moment. A missing file did not."""

    try:
        return changed_time(path.lstat()) > moment
    except OSError:
        return False


def apply(
    root: Path,
    entries: Iterable[Mapping[str, object]],
    *,
    created: float,
    scratch_base: Path | None = None,
    extra_dirs: Sequence[Path] = (),
) -> Iterator[tuple[str, str]]:
    """Delete each planned path that still passes every check, and stop at the first failure.

    Args:
        root: Repository root.
        entries: Plan entries, in plan order.
        created: Time when the plan was made. Apply keeps a unit with a later file change.
        scratch_base: Scratchpad root of the plan.
        extra_dirs: Note folders of the plan.

    Yields:
        Each entry path with its result, when the result is known.
    """

    items = list(entries)
    planned = {str(item.get("path", "")) for item in items}

    def names() -> Index:
        """Return the names of now, also those of naming files that changed after the plan."""

        sessions = session_paths(scratch_base) if scratch_base else []
        found = notes(root, unit_paths(root), sessions, scratch_base)
        sources = {note.source for note in found}
        fresh = {source for source in sources if changed_after(root / source, created)}
        return Index.of(cited(mentions(root, extra_dirs), found, planned, fresh))

    check = Check(root, names(), scratch_base, created)
    read_at = time.time()
    stopped = False
    for item in items:
        path = str(item.get("path", ""))
        if stopped:
            yield path, "not reached"
            continue
        if time.time() - read_at >= INDEX_SECONDS:
            check.index = names()
            check.unit_work.clear()
            read_at = time.time()
        result = check.delete(item)
        yield path, result
        stopped = not result.startswith("deleted")


@dataclass
class Check:
    """What apply checks each plan entry against.

    Attributes:
        root: Repository root.
        index: Named paths at the time of apply.
        scratch_base: Scratchpad root of the plan.
        created: Time when the plan was made.
        unit_work: Newest file change of each unit that apply walked, by unit.
    """

    root: Path
    index: Index
    scratch_base: Path | None
    created: float
    unit_work: dict[str, float] = field(default_factory=dict)

    def delete(self, item: Mapping[str, object]) -> str:
        """Check one plan entry again, and delete its path when each check passes.

        Args:
            item: Plan entry.

        Returns:
            ``deleted N bytes``, ``skipped:`` and the failed check, or ``failed:`` and the
            error of the deletion or of the removal of a worktree record.
        """

        path = str(item.get("path", ""))
        unit = str(item.get("unit", ""))
        if not path or not unit or not within(path, unit) or posixpath.normpath(path) != path:
            return "skipped: not a normal path in its unit"
        target = Path(path)
        session = target.is_absolute()
        if session:
            if (
                self.scratch_base is None
                or target.name in ("", ".", "..")
                or target.parent != self.scratch_base
                or not is_session(target)
            ):
                return "skipped: not a session folder of the scratchpad root"
            base = self.scratch_base
            key = unit_key = scratch_key(target)
        else:
            refusal = self.refusal(path)
            if refusal:
                return refusal
            target = self.root / path
            base = self.root
            key, unit_key = path, unit
        if key and key in self.index.named:
            return "skipped: a file names it"
        if unit_key and unit_key in self.index.recorded:
            return "skipped: a file other than a CHANGELOG names its unit"
        if self.unit_changed(unit):
            return "skipped: a file in its unit changed after the plan"
        planned = (item.get("files"), item.get("bytes"), item.get("latest"))
        try:
            facts = walk(target)
            if planned != (facts.files, facts.size, facts.latest):
                return "skipped: changed after the plan"
            if facts.media:
                return "skipped: it holds a capture-like file"
            held = risks(facts, base)
            if held:
                return f"skipped: {held[0]}"
            if worktree_records(facts) != item.get("worktree_records"):
                return "skipped: its worktrees differ from the plan"
            records = [
                (common, copy) for copy in facts.copies if (common := worktree_common(copy))
            ]
            facts = walk(target)
        except OSError as error:
            return f"skipped: {error}"
        if planned != (facts.files, facts.size, facts.latest):
            return "skipped: changed during the checks"
        if session and time.time() - facts.latest < SCRATCHPAD_MIN_DAYS * DAY:
            return f"skipped: changed in the last {SCRATCHPAD_MIN_DAYS} days"
        try:
            if is_folder(target):
                shutil.rmtree(target)
            else:
                target.unlink()
        except OSError as error:
            return f"failed: {error}"
        stays = drop_records(records)
        if stays:
            return (
                f"failed: deleted {facts.size} bytes, but Git keeps the record of {stays[0]}"
            )
        return f"deleted {facts.size} bytes"

    def refusal(self, path: str) -> str | None:
        """Return why apply refuses a path below ``tmp/``, or ``None``."""

        parts = PurePosixPath(path).parts
        if len(parts) < 2 or parts[0] != "tmp" or ".." in parts:
            return "skipped: not a path below tmp/"
        ancestors = (self.root.joinpath(*parts[:depth]) for depth in range(1, len(parts)))
        if any(folder.is_symlink() for folder in ancestors):
            return "skipped: a link is on the way to it"
        if git(self.root, "ls-files", "--", path).strip():
            return "skipped: Git tracks a file in it"
        return None

    def unit_changed(self, unit: str) -> bool:
        """Return whether a file in a unit changed after the plan was made."""

        if unit not in self.unit_work:
            folder = self.root / unit
            self.unit_work[unit] = walk(folder).last_work() if folder.exists() else 0.0
        return self.unit_work[unit] > self.created


def report(units: Sequence[Unit], pads: Sequence[Scratchpad]) -> str:
    """Return the report text: totals by class, the largest units, holds, and scratchpads."""

    lines = [
        REPORT_MARK,
        "| Class | Units | GiB | Cache GiB | Copy GiB |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for kind in KINDS:
        chosen = [unit for unit in units if unit.kind == kind]
        lines.append(
            f"| {kind} | {len(chosen)} | {sum(u.size for u in chosen) / GIB:.2f} | "
            f"{sum(u.cache_size for u in chosen) / GIB:.2f} | "
            f"{sum(u.copy_size for u in chosen) / GIB:.2f} |"
        )
    for kind in KINDS:
        chosen = sorted((unit for unit in units if unit.kind == kind), key=lambda u: -u.size)
        if chosen:
            lines += ["", f"Largest {kind} units:"]
            lines += [
                f"- {unit.size / GIB:6.2f} GiB  {unit.path}"
                + (f"  ({', '.join(unit.citations[:2])})" if unit.citations else "")
                for unit in chosen[:REPORT_LIMIT]
            ]
    held = [unit for unit in units if unit.risks]
    if held:
        lines += ["", "Units that the plan keeps for their repository copies:"]
        lines += [f"- {unit.path}: {'; '.join(unit.risks)}" for unit in held]
    if pads:
        lines += ["", "Session scratchpads:"]
        lines += [
            f"- {pad.size / GIB:6.2f} GiB  {pad.age_days:5.1f} days  {pad.path}"
            + (f"  held: {'; '.join(pad.held)}" if pad.held else "")
            for pad in pads
        ]
    return "\n".join(lines)


def default_scratch_base() -> Path | None:
    """Return the scratchpad root of Claude Code sessions for this user, when it exists."""

    for name in (f"/private/tmp/claude-{os.getuid()}/s", f"/tmp/claude-{os.getuid()}/s"):
        base = Path(name)
        if base.is_dir():
            return base
    return None


def cite_folders(root: Path, given: Sequence[Path]) -> list[Path]:
    """Return the note folders: the given ones and the agent memory folder of the checkout."""

    folders = [folder.resolve() for folder in given]
    project = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    memory = Path.home() / ".claude" / "projects" / project / "memory"
    if memory.is_dir() and memory.resolve() not in folders:
        folders.append(memory.resolve())
    return folders


def days(text: str) -> float:
    """Return a count of days of 1 or more, for ``--min-age-days``."""

    value = float(text)
    if not value >= 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    """Run the report, or apply a reviewed plan, and return the exit status."""

    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.tmp_audit",
        description="Report stale content in tmp/ and plan or apply its guarded deletion.",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument("--min-age-days", type=days, default=14, help="days without a change")
    parser.add_argument("--plan", type=Path, help="write the deletion plan to this JSON file")
    parser.add_argument("--apply", type=Path, help="delete the entries of an approved plan")
    parser.add_argument("--approve", help="SHA-256 sum of the approved plan file, for --apply")
    parser.add_argument(
        "--cite-dir",
        type=Path,
        action="append",
        default=[],
        help="folder of more Markdown files whose tmp/ paths count as citations",
    )
    parser.add_argument("--scratchpads", type=Path, help="scratchpad root of agent sessions")
    parser.add_argument(
        "--include-scratchpads", action="store_true", help="plan old session folders too"
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        root = Path(git(args.repo, "rev-parse", "--show-toplevel").strip())
        if args.apply:
            return apply_plan(root, args.apply, args.approve)
        return run(root, args)
    except AuditError as error:
        print(f"tmp_audit: {error}", file=sys.stderr)
        return 2


def run(root: Path, args: argparse.Namespace) -> int:
    """Print the report, write the plan when ``--plan`` names a file, and return 0."""

    now = time.time()
    base = args.scratchpads or default_scratch_base()
    cite_dirs = cite_folders(root, args.cite_dir)
    least = max(args.min_age_days, SCRATCHPAD_MIN_DAYS) if args.include_scratchpads else None
    result = survey(
        root,
        mentions(root, cite_dirs),
        now=now,
        min_age_days=args.min_age_days,
        scratch_base=base,
        scratch_days=least,
    )
    print(report(result.units, result.pads))
    if args.plan:
        entries = plan(result.units, root)
        entries += [
            entry(str(pad.path), str(pad.path), walk(pad.path), "old scratchpad")
            for pad in result.pads
            if pad.due(least)
        ]
        saved = {
            "tmp_audit": "plan",
            "root": str(root),
            "created": now,
            "min_age_days": args.min_age_days,
            "cite_dirs": [str(folder) for folder in cite_dirs],
            "scratch_base": str(base) if base else "",
            "entries": entries,
        }
        data = (json.dumps(saved, indent=1) + "\n").encode("utf-8")
        args.plan.write_bytes(data)
        total = sum(item["bytes"] for item in entries)
        code = sum(item["code_files"] for item in entries)
        records = sum(len(item["worktree_records"]) for item in entries)
        kept = sum(1 for item in entries if item["copies_left"])
        print(
            f"\nplan: {len(entries)} entries, {total / GIB:.2f} GiB, {code} scripts, "
            f"{records} worktree records, {kept} entries with a copy that stays, "
            f"in {args.plan}\nsha256: {hashlib.sha256(data).hexdigest()}"
        )
    return 0


def apply_plan(root: Path, plan_file: Path, approve: str | None) -> int:
    """Apply an approved plan file, print each result, and return the exit status."""

    data = plan_file.read_bytes()
    if approve != hashlib.sha256(data).hexdigest():
        print(
            f"tmp_audit: --approve is not the SHA-256 sum of {plan_file}. Read the plan, "
            "get our approval, and pass the sum that the plan step printed.",
            file=sys.stderr,
        )
        return 2
    saved = json.loads(data)
    if (
        not isinstance(saved, dict)
        or saved.get("tmp_audit") != "plan"
        or not all(key in saved for key in PLAN_KEYS)
    ):
        print(f"tmp_audit: {plan_file} is not a plan of this command.", file=sys.stderr)
        return 2
    if Path(saved["root"]) != root:
        print(f"tmp_audit: {plan_file} is a plan of {saved['root']}.", file=sys.stderr)
        return 2
    results = apply(
        root,
        saved["entries"],
        created=float(saved["created"]),
        scratch_base=Path(saved["scratch_base"]) if saved["scratch_base"] else None,
        extra_dirs=[Path(folder) for folder in saved["cite_dirs"]],
    )
    failed = False
    for path, result in results:
        print(f"{result}  {path}", flush=True)
        failed = failed or not result.startswith("deleted")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
