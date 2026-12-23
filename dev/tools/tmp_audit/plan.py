"""Sort ``tmp/`` into units and classes, and plan the deletion of stale content.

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

Two kinds of change do not make a unit active. Operating system files, such as ``.DS_Store``,
change when a file browser opens a folder. A bulk rewrite, such as a formatter run over all
task records, changes the content of old files of many units in the same minute. A minute in
which the content of old files of ``BULK_UNITS`` or more units changed is a bulk rewrite. A
file that was made in the minute of its last change is new, and it always counts. So does a
status change without a content change, such as the arrival of a copy that keeps old times.

Caches that a tool can make again, such as ``node_modules`` and ``.venv``, count toward the
cache size, and repository copies toward the copy size. A copy with work keeps its unit out of
the plan.

The plan lists each stale unit whole. For a history unit, it lists each file and folder that
holds no cited file, except the Markdown files at the unit's top level. CHANGELOG links to the
unit then still open. ``--include-scratchpads`` adds each session folder that did not change
for ``--min-age-days`` days, and for ``SCRATCHPAD_MIN_DAYS`` days at least. A session folder
is a folder below the scratchpad root that holds a ``scratchpad`` folder. It stays out when it
holds a capture-like file or a copy with work, or a file names it.

Each entry names its size and count of files, the copies that stay after its deletion, and the
Git records of the worktrees in it, which apply removes too. A capture-like file never enters
the plan, so an entry with no copy that stays holds only records, logs, and outputs of a task.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
from typing import TypedDict

from dev.tools.tmp_audit.gitcheck import (
    git,
    kept_copy,
    risks,
    shared_folders,
    worktree_records,
)
from dev.tools.tmp_audit.names import (
    REPORT_MARK,
    Index,
    cited,
    lineage,
    notes,
    outside_changelog,
    scratch_key,
    within,
)
from dev.tools.tmp_audit.walk import Facts, is_folder, walk

DAY = 86400
GIB = 1024**3
BULK_UNITS = 20
SCRATCHPAD_MIN_DAYS = 7
REPORT_LIMIT = 15
# Areas whose repository folder moved: yolo/ became vision/ on December 12.
MOVED_AREAS = frozenset({"yolo"})
KINDS = ("active", "media", "cited", "history", "stale")
# Keys that each plan file holds, beside its mark "tmp_audit": "plan".
PLAN_KEYS = ("root", "created", "min_age_days", "cite_dirs", "scratch_base", "entries")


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
        copies_left: The branch or remote that keeps the commits of each copy in the path.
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


@dataclass(frozen=True)
class Unit:
    """One unit of ``tmp/`` and the facts that decide its class.

    Attributes:
        path: Path relative to the repository root.
        kind: Class, one of ``KINDS``.
        facts: Facts of its walk.
        citations: Files that name a path in the unit, CHANGELOG files included.
        cited_paths: Paths in the unit that a file names.
        risks: Copies in the unit with work that a deletion would lose, with the reason.
    """

    path: str
    kind: str
    facts: Facts
    citations: tuple[str, ...]
    cited_paths: tuple[str, ...]
    risks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Scratchpad:
    """One session folder below the scratchpad root.

    Attributes:
        path: Session folder.
        facts: Facts of its walk.
        age_days: Days since its newest change.
        held: Reasons that keep the folder out of the plan, such as a copy with work.
    """

    path: Path
    facts: Facts
    age_days: float
    held: tuple[str, ...] = ()

    def due(self, days: float | None) -> bool:
        """Return whether the plan lists the folder: old enough, and nothing holds it."""

        return days is not None and self.age_days >= days and not self.held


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
                facts=facts,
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
        tracked: Names from tracked files and cite folders.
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
        path=path, facts=facts, age_days=(now - facts.latest) / DAY, held=tuple(held)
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
        "copies_left": [kept_copy(copy) for copy in facts.copies],
        "worktree_records": worktree_records(shared_folders(facts)),
    }


def scratch_entries(pads: Iterable[Scratchpad], days: float | None) -> list[Entry]:
    """Return a plan entry for each session folder that is due at ``days``."""

    return [
        entry(str(pad.path), str(pad.path), walk(pad.path), "old scratchpad")
        for pad in pads
        if pad.due(days)
    ]


def plan_file_bytes(
    *,
    root: Path,
    created: float,
    min_age_days: float,
    cite_dirs: Sequence[Path],
    scratch_base: Path | None,
    entries: Sequence[Entry],
) -> bytes:
    """Return the bytes of a plan file. Their SHA-256 sum is the approval of the plan."""

    saved = {
        "tmp_audit": "plan",
        "root": str(root),
        "created": created,
        "min_age_days": min_age_days,
        "cite_dirs": [str(folder) for folder in cite_dirs],
        "scratch_base": str(scratch_base) if scratch_base else "",
        "entries": entries,
    }
    return (json.dumps(saved, indent=1) + "\n").encode("utf-8")


def report(units: Sequence[Unit], pads: Sequence[Scratchpad]) -> str:
    """Return the report text: totals by class, the largest units, holds, and scratchpads."""

    lines = [
        REPORT_MARK,
        "| Class | Units | GiB | Cache GiB | Copy GiB |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for kind in KINDS:
        chosen = [unit.facts for unit in units if unit.kind == kind]
        lines.append(
            f"| {kind} | {len(chosen)} | {sum(f.size for f in chosen) / GIB:.2f} | "
            f"{sum(f.cache_size for f in chosen) / GIB:.2f} | "
            f"{sum(f.copy_size for f in chosen) / GIB:.2f} |"
        )
    for kind in KINDS:
        chosen_units = sorted(
            (unit for unit in units if unit.kind == kind), key=lambda u: -u.facts.size
        )
        if chosen_units:
            lines += ["", f"Largest {kind} units:"]
            lines += [
                f"- {unit.facts.size / GIB:6.2f} GiB  {unit.path}"
                + (f"  ({', '.join(unit.citations[:2])})" if unit.citations else "")
                for unit in chosen_units[:REPORT_LIMIT]
            ]
    held = [unit for unit in units if unit.risks]
    if held:
        lines += ["", "Units that the plan keeps for their repository copies:"]
        lines += [f"- {unit.path}: {'; '.join(unit.risks)}" for unit in held]
    if pads:
        lines += ["", "Session scratchpads:"]
        lines += [
            f"- {pad.facts.size / GIB:6.2f} GiB  {pad.age_days:5.1f} days  {pad.path}"
            + (f"  held: {'; '.join(pad.held)}" if pad.held else "")
            for pad in pads
        ]
    return "\n".join(lines)
