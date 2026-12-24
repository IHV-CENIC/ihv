"""Find the files that name a path below ``tmp/`` or in a session scratchpad.

Tracked files name paths, and so do the Markdown files of each cite folder: each
``--cite-dir`` folder and the agent memory folder of the checkout. A link to a commit on the
Git host, such as ``/-/blob/<commit>/tmp/...``, does not count. Records, scripts, and settings
in ``tmp/`` and in the session scratchpads name paths too, with a ``tmp/`` path or a relative
Markdown link. Such a name counts only while the plan keeps its file, and only for a path
outside its own unit. A Markdown copy or draft of a TODO or CHANGELOG file names nothing,
because the tracked file is the authority. A saved report names nothing either.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
from urllib.parse import unquote

from dev.tools.tmp_audit.gitcheck import git
from dev.tools.tmp_audit.walk import CACHE_NAMES, CODE_SUFFIXES, is_copy

TEXT_LIMIT = 1024**2
# Records, scripts, and settings name the paths that a task needs. Data and logs do not count.
NAMING_SUFFIXES = CODE_SUFFIXES | {".md", ".yaml", ".yml", ".toml"}
# Markdown copies and drafts of TODO and CHANGELOG files, such as CHANGELOG.before.md.
# They repeat the names of the tracked files, which are the authority.
RECORD_COPY = re.compile(r"(^|[^a-z])(todo|changelog)([^a-z]|$)", re.IGNORECASE)
# Also a POSIX extended expression, for git grep. Group 1 is the commit link part.
MENTION = re.compile(r"(-/(blob|tree)/[0-9a-f]{7,40}/)?tmp/[A-Za-z0-9._@%+=:,~/-]+")
LINK = re.compile(r"\]\(<?([^)<>\s]+)>?\)")
LINE_SUFFIX = re.compile(r"(:\d+)+$")
# The first line of the report, so that a saved report names no path for later runs.
REPORT_MARK = "<!-- tmp_audit report -->"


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


def mentions(root: Path, cite_dirs: Sequence[Path] = ()) -> dict[str, set[str]]:
    """Return each ``tmp/`` path that a tracked file or a cite folder names, with the files.

    Args:
        root: Repository root.
        cite_dirs: Cite folders, whose Markdown files name paths too.

    Returns:
        A map from each named path to the files that name it.
    """

    output = git(root, "grep", "-I", "--null", "-o", "-E", MENTION.pattern, ok=(0, 1))
    pairs = [line.split("\0", 1) for line in output.splitlines() if "\0" in line]
    for folder in cite_dirs:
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
        tracked: Names from tracked files and cite folders.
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
