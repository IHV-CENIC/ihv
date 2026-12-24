"""Walk a path of ``tmp/`` or of a scratchpad, and keep what the audit needs in ``Facts``.

Each file counts, also in caches and in copies of a repository, but not inside ``.git``.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
import os
from pathlib import Path
import re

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
MEDIA = re.compile(
    r"^(DJI|IMG|VID|GOPR)_?\d+"
    r"|\.(dng|insv|insp|lrf|lrv|srt|mp4|m4v|mov|avi|mkv|mts|360|osv|heic|heif"
    r"|arw|cr2|cr3|nef|orf|rw2|raf)$",
    re.IGNORECASE,
)


@dataclass
class Facts:
    """What one walk of a path finds.

    Attributes:
        size: Size of all files, ``.git`` folders included.
        cache_size: Size of reproducible caches.
        copy_size: Size of repository copies.
        files: Count of files and links outside ``.git`` folders.
        scripts: Scripts outside caches and copies.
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
    scripts: list[Path] = field(default_factory=list)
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

    @property
    def code_files(self) -> int:
        """Return the count of scripts outside caches and copies."""

        return len(self.scripts)

    def add_file(self, path: Path, info: os.stat_result, part: str) -> None:
        """Count one file or link of the ``work``, ``cache``, or ``copy`` part of a unit."""

        name = path.name
        changed = changed_time(info)
        self.files += 1
        self.add_size(info.st_size, part)
        self.latest = max(self.latest, changed)
        self.media = self.media or bool(MEDIA.search(name))
        if part == "work" and path.suffix in CODE_SUFFIXES:
            self.scripts.append(path)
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


def walk(path: Path) -> Facts:
    """Return the facts of a file, or of each file and folder below a folder.

    The walk follows no link. Files inside a ``.git`` folder count only toward the size.
    """

    facts = Facts()
    info = path.lstat()
    if path.is_symlink() or not path.is_dir():
        facts.add_file(path, info, "work")
        return facts
    facts.latest = changed_time(info)
    # A walk that starts in a cache, such as a unit or plan entry named node_modules, finds no
    # scripts and no work in it.
    stack = [(path, "cache" if path.name in CACHE_NAMES else "work")]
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
                facts.add_file(Path(entry.path), stat, part)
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
