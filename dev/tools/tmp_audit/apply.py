"""Delete the entries of an approved plan, each only after it passes every check again.

Apply reads a plan only when the plan file has the approved SHA-256 sum and is a plan of this
checkout. Then it deletes an entry only when each check passes:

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

Apply gives each result when it is known. It stops at the first entry that fails a check or
meets an error, and marks the later entries as not reached. After it deletes a path, it removes
the Git record of each worktree in the path with ``git worktree remove``, which acts on that
one record. A record that stays is an error. Apply changes nothing else outside the plan.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import time
from typing import Any, Literal

from dev.tools.tmp_audit.gitcheck import (
    drop_records,
    git,
    risks,
    shared_folders,
    worktree_records,
)
from dev.tools.tmp_audit.names import Index, cited, mentions, notes, scratch_key, within
from dev.tools.tmp_audit.plan import (
    DAY,
    PLAN_KEYS,
    SCRATCHPAD_MIN_DAYS,
    is_session,
    session_paths,
    unit_paths,
)
from dev.tools.tmp_audit.walk import changed_time, is_folder, walk

# Apply reads the names again after this many seconds, so a new name counts soon.
INDEX_SECONDS = 60

Status = Literal["deleted", "skipped", "failed", "not reached"]


@dataclass(frozen=True)
class Outcome:
    """The result of one plan entry.

    Attributes:
        status: ``deleted``, or ``skipped`` when a check failed and the path stays. Also
            ``failed`` when the deletion or the removal of a worktree record met an error, or
            ``not reached`` after an earlier entry stopped apply.
        detail: The size that went, the failed check, or the error.
    """

    status: Status
    detail: str = ""

    def __str__(self) -> str:
        """Return the printed result, such as ``deleted 12 bytes`` or ``skipped: why``."""

        if self.status in ("skipped", "failed"):
            return f"{self.status}: {self.detail}"
        return f"{self.status} {self.detail}".strip()

    @property
    def deleted(self) -> bool:
        """Return whether the path went without an error, so apply goes on."""

        return self.status == "deleted"


class PlanRefused(Exception):
    """A plan file that apply refuses: not approved, not a plan, or of another checkout."""


def read_plan(root: Path, plan_file: Path, approve: str | None) -> dict[str, Any]:
    """Return the saved plan, after the checks of its approval, its form, and its checkout.

    Raises:
        PlanRefused: The sum is not ``approve``, the file is not a plan, or its root is not
            ``root``.
    """

    data = plan_file.read_bytes()
    if approve != hashlib.sha256(data).hexdigest():
        raise PlanRefused(
            f"--approve is not the SHA-256 sum of {plan_file}. Read the plan, get our "
            "approval, and pass the sum that the plan step printed."
        )
    saved = json.loads(data)
    if (
        not isinstance(saved, dict)
        or saved.get("tmp_audit") != "plan"
        or not all(key in saved for key in PLAN_KEYS)
    ):
        raise PlanRefused(f"{plan_file} is not a plan of this command.")
    if Path(saved["root"]) != root:
        raise PlanRefused(f"{plan_file} is a plan of {saved['root']}.")
    return saved


def _skipped(detail: str) -> Outcome:
    return Outcome("skipped", detail)


def changed_after(path: Path, moment: float) -> bool:
    """Return whether a file changed after a moment. A missing file did not."""

    try:
        return changed_time(path.lstat()) > moment
    except OSError:
        return False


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

    def refresh(self, index: Index) -> None:
        """Take the names of now, and walk each unit again when an entry needs it."""

        self.index = index
        self.unit_work.clear()

    def delete(self, item: Mapping[str, object]) -> Outcome:
        """Check one plan entry again, and delete its path when each check passes.

        Args:
            item: Plan entry.

        Returns:
            The outcome of the entry.
        """

        path = str(item.get("path", ""))
        unit = str(item.get("unit", ""))
        if not path or not unit or not within(path, unit) or posixpath.normpath(path) != path:
            return _skipped("not a normal path in its unit")
        target = Path(path)
        session = target.is_absolute()
        if session:
            if (
                self.scratch_base is None
                or target.name in ("", ".", "..")
                or target.parent != self.scratch_base
                or not is_session(target)
            ):
                return _skipped("not a session folder of the scratchpad root")
            base = self.scratch_base
            key = unit_key = scratch_key(target)
        else:
            refusal = self.refusal(path)
            if refusal:
                return _skipped(refusal)
            target = self.root / path
            base = self.root
            key, unit_key = path, unit
        if key and key in self.index.named:
            return _skipped("a file names it")
        if unit_key and unit_key in self.index.recorded:
            return _skipped("a file other than a CHANGELOG names its unit")
        if self.unit_changed(unit):
            return _skipped("a file in its unit changed after the plan")
        planned = (item.get("files"), item.get("bytes"), item.get("latest"))
        try:
            facts = walk(target)
            if planned != (facts.files, facts.size, facts.latest):
                return _skipped("changed after the plan")
            if facts.media:
                return _skipped("it holds a capture-like file")
            held = risks(facts, base)
            if held:
                return _skipped(held[0])
            shared = shared_folders(facts)
            if worktree_records(shared) != item.get("worktree_records"):
                return _skipped("its worktrees differ from the plan")
            facts = walk(target)
        except OSError as error:
            return _skipped(str(error))
        if planned != (facts.files, facts.size, facts.latest):
            return _skipped("changed during the checks")
        if session and time.time() - facts.latest < SCRATCHPAD_MIN_DAYS * DAY:
            return _skipped(f"changed in the last {SCRATCHPAD_MIN_DAYS} days")
        try:
            if is_folder(target):
                shutil.rmtree(target)
            else:
                target.unlink()
        except OSError as error:
            return Outcome("failed", str(error))
        stays = drop_records((common, copy) for copy, common in shared.items())
        if stays:
            return Outcome(
                "failed", f"deleted {facts.size} bytes, but Git keeps the record of {stays[0]}"
            )
        return Outcome("deleted", f"{facts.size} bytes")

    def refusal(self, path: str) -> str | None:
        """Return why apply refuses a path below ``tmp/``, or ``None``."""

        parts = PurePosixPath(path).parts
        if len(parts) < 2 or parts[0] != "tmp" or ".." in parts:
            return "not a path below tmp/"
        ancestors = (self.root.joinpath(*parts[:depth]) for depth in range(1, len(parts)))
        if any(folder.is_symlink() for folder in ancestors):
            return "a link is on the way to it"
        if git(self.root, "ls-files", "--", path).strip():
            return "Git tracks a file in it"
        return None

    def unit_changed(self, unit: str) -> bool:
        """Return whether a file in a unit changed after the plan was made."""

        if unit not in self.unit_work:
            folder = self.root / unit
            self.unit_work[unit] = walk(folder).last_work() if folder.exists() else 0.0
        return self.unit_work[unit] > self.created


def apply(
    root: Path,
    entries: Iterable[Mapping[str, object]],
    *,
    created: float,
    scratch_base: Path | None = None,
    cite_dirs: Sequence[Path] = (),
) -> Iterator[tuple[str, Outcome]]:
    """Delete each planned path that still passes every check, and stop at the first failure.

    Args:
        root: Repository root.
        entries: Plan entries, in plan order.
        created: Time when the plan was made. Apply keeps a unit with a later file change.
        scratch_base: Scratchpad root of the plan.
        cite_dirs: Cite folders of the plan.

    Yields:
        Each entry path with its outcome, when the outcome is known.
    """

    items = list(entries)
    planned = {str(item.get("path", "")) for item in items}

    def names() -> Index:
        """Return the names of now, also those of naming files that changed after the plan."""

        sessions = session_paths(scratch_base) if scratch_base else []
        found = notes(root, unit_paths(root), sessions, scratch_base)
        sources = {note.source for note in found}
        fresh = {source for source in sources if changed_after(root / source, created)}
        return Index.of(cited(mentions(root, cite_dirs), found, planned, fresh))

    check = Check(root, names(), scratch_base, created)
    read_at = time.time()
    stopped = False
    for item in items:
        path = str(item.get("path", ""))
        if stopped:
            yield path, Outcome("not reached")
            continue
        if time.time() - read_at >= INDEX_SECONDS:
            check.refresh(names())
            read_at = time.time()
        outcome = check.delete(item)
        yield path, outcome
        stopped = not outcome.deleted
