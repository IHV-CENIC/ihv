"""Commit our own changes from a private index in the shared checkout.

Several agent sessions work in one checkout. They stage files, edit ``TODO.md`` and
``CHANGELOG.md``, and commit while we work, so a plain ``git commit`` can take their work.
[GIT.md](../../GIT.md#shared-checkout) asks for a private index. This command does each step
of that procedure, so no session writes its own copy of it:

1. Read the commit of the current branch (``OLD``) and build a private index from it.
2. Stage each ``--path`` whole from the working tree. A missing file becomes a deletion.
3. Remove each ``--untrack`` path from the index only. The working files stay on disk.
4. For each ``--hunks FILE=TEXT``, take only the hunks of ``git diff -U0 OLD -- FILE`` whose
   changed lines contain ``TEXT``, and apply them to the ``OLD`` version of the file. Other
   sessions' edits in the same file stay out of the commit. The text matches across line
   breaks, so a reflowed paragraph still matches. A hunk can join our change to the adjacent
   change of another session, as on December 30, when our one added TODO line took 154 lines
   of done items that another session removed. So a selected hunk is refused when the side
   that holds no ``TEXT`` holds more whole paragraphs, with a blank line before and after
   them, than the side that holds it. Name a text of those lines when they are ours too.
5. Refuse a shared record (``TODO.md`` or ``CHANGELOG.md``) as a whole path, bytecode, and
   paths under ``tmp/``. Run the pre-commit hook on the private index, because
   ``git commit-tree`` skips hooks.
6. Write the tree, make the commit with ``OLD`` as its parent, and move the branch from
   ``OLD`` to the commit with a compare-and-swap. When another session moved the branch first,
   stop. Running the command again builds the commit on the new branch head.
7. In the shared index, update each committed path whose entry still equals ``OLD``, and move
   each stale entry. An entry that another session staged stays, and the command names it. A
   stale entry holds the file of an earlier commit and differs from the working file. A commit
   that skipped this step leaves one, and a plain ``git commit`` would revert the file with
   it. A deliberate revert keeps the working file equal to its entry, so it stays.

Run it from the repository root, for example::

    python3 -m dev.tools.shared_commit -F message.txt --path dev/tools/x.py \\
        --path tests/dev/tools/test_x.py --hunks 'TODO.md=Stop tmp/ from filling up' \\
        --hunks 'CHANGELOG.md=python3 -m dev.tools.x'

Add ``--dry-run`` to print the plan without a commit. The command exits 0 after a commit or a
dry run, 1 when it refuses the request or finds nothing to commit, and 2 when another session
moved the branch.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile

SHARED_RECORDS = frozenset({"TODO.md", "CHANGELOG.md"})
NULL_SHA = "0" * 40
STALE_DEPTH = 1000
ENCODING = "utf-8"
ERRORS = "surrogateescape"
_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_SPACE = re.compile(r"\s+")


class RequestError(Exception):
    """The request is unsafe, empty, or does not match the working tree."""


class MainMoved(Exception):
    """Another session moved the branch between our read and our compare-and-swap."""


@dataclass(frozen=True)
class Hunk:
    """One zero-context hunk of a unified diff.

    Attributes:
        old_start: First removed line, counted from 1. For an insertion, the line after which
            the added lines go, where 0 means the start of the file.
        old_count: Number of removed lines.
        removed: Removed lines with their line ends.
        added: Added lines with their line ends.
    """

    old_start: int
    old_count: int
    removed: tuple[str, ...]
    added: tuple[str, ...]

    def text(self) -> str:
        """Return the changed lines as one string with each run of whitespace as one space."""

        return _joined((*self.removed, *self.added))


def _joined(lines: Iterable[str]) -> str:
    """Return lines as one string with each run of whitespace as one space."""

    return _SPACE.sub(" ", " ".join(lines)).strip()


def _whole_paragraphs(lines: Sequence[str]) -> int:
    """Return the number of runs of text lines with a blank line before and after them."""

    shape = "".join("t" if line.strip() else "b" for line in lines)
    return len(re.findall(r"(?<=b)t+(?=b)", shape))


@dataclass(frozen=True)
class Request:
    """One commit request.

    Attributes:
        root: Repository root.
        message: Commit message.
        paths: Paths to stage whole from the working tree.
        untrack: Paths to remove from the index only.
        hunks: Hunk texts to select, by record path.
        dry_run: Print the plan and stop before the commit.
    """

    root: Path
    message: str
    paths: tuple[str, ...] = ()
    untrack: tuple[str, ...] = ()
    hunks: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    dry_run: bool = False


class Git:
    """Run Git in one repository, with the shared index or a private index."""

    def __init__(self, root: Path, index: Path | None = None) -> None:
        """Keep the repository root and the optional private index file.

        Args:
            root: Repository root.
            index: Private index file, or ``None`` for the shared index.
        """

        self.root = root
        self.index = index

    def environment(self) -> dict[str, str]:
        """Return the process environment with this runner's index file."""

        env = dict(os.environ)
        env.pop("GIT_INDEX_FILE", None)
        if self.index is not None:
            env["GIT_INDEX_FILE"] = str(self.index)
        return env

    def run(self, *args: str, stdin: str | None = None, check: bool = True) -> str:
        """Run one Git command and return its standard output.

        Output and input pass as UTF-8 bytes without line-end changes, so a blob keeps each
        byte.

        Args:
            *args: Git arguments.
            stdin: Text for standard input.
            check: Raise ``RequestError`` on a nonzero exit.

        Returns:
            The standard output.
        """

        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            input=None if stdin is None else stdin.encode(ENCODING, ERRORS),
            capture_output=True,
            env=self.environment(),
        )
        if check and result.returncode != 0:
            error = result.stderr.decode(ENCODING, ERRORS).strip()
            raise RequestError(f"git {' '.join(args)}: {error}")
        return result.stdout.decode(ENCODING, ERRORS)

    def succeeds(self, *args: str) -> bool:
        """Run one Git command and return whether it exited 0."""

        return (
            subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True,
                env=self.environment(),
            ).returncode
            == 0
        )


def parse_hunks(diff: str) -> list[Hunk]:
    """Return the hunks of a ``git diff -U0`` output for one file.

    Args:
        diff: Unified diff text with zero context lines.

    Returns:
        The hunks in file order.
    """

    hunks: list[Hunk] = []
    start = count = 0
    removed: list[str] = []
    added: list[str] = []
    last: list[str] | None = None
    in_hunk = False

    def close() -> None:
        if in_hunk:
            hunks.append(Hunk(start, count, tuple(removed), tuple(added)))

    for line in diff.splitlines():
        header = _HUNK_HEADER.match(line)
        if header:
            close()
            start = int(header.group(1))
            count = 1 if header.group(2) is None else int(header.group(2))
            removed, added, last, in_hunk = [], [], None, True
        elif in_hunk and line.startswith("-"):
            removed.append(line[1:] + "\n")
            last = removed
        elif in_hunk and line.startswith("+"):
            added.append(line[1:] + "\n")
            last = added
        elif in_hunk and line.startswith("\\") and last:
            last[-1] = last[-1][:-1]
    close()
    return hunks


def apply_hunks(base: str, hunks: Iterable[Hunk]) -> str:
    """Apply zero-context hunks to the text that they were made from.

    Args:
        base: The original text.
        hunks: Hunks from a diff of that text.

    Returns:
        The text with each hunk applied.

    Raises:
        RequestError: When a hunk's removed lines differ from the base.
    """

    lines = base.splitlines(keepends=True)
    for hunk in sorted(hunks, key=lambda item: item.old_start, reverse=True):
        at = hunk.old_start if hunk.old_count == 0 else hunk.old_start - 1
        if tuple(lines[at : at + hunk.old_count]) != hunk.removed:
            raise RequestError(f"the hunk at line {hunk.old_start} does not match its base")
        lines[at : at + hunk.old_count] = list(hunk.added)
    return "".join(lines)


def select_hunks(hunks: Sequence[Hunk], texts: Iterable[str]) -> tuple[list[Hunk], list[Hunk]]:
    """Split hunks into those whose changed lines contain one of the texts, and the rest.

    Args:
        hunks: Hunks of one file.
        texts: Texts to find. Whitespace runs match any whitespace run.

    Returns:
        The selected hunks and the hunks left behind.

    Raises:
        RequestError: When a text matches no hunk, or a selected hunk also changes another
            paragraph: the side of the hunk without a text holds more whole paragraphs than
            the side with it.
    """

    wanted = [_SPACE.sub(" ", text).strip() for text in texts]
    selected = [hunk for hunk in hunks if any(text in hunk.text() for text in wanted)]
    for text in wanted:
        if not any(text in hunk.text() for hunk in hunks):
            raise RequestError(f"no changed line contains {text!r}")
    for hunk in selected:
        removed, added = _joined(hunk.removed), _joined(hunk.added)
        in_removed = any(text in removed for text in wanted)
        in_added = any(text in added for text in wanted)
        if in_removed == in_added:
            continue
        ours, other = (hunk.removed, hunk.added) if in_removed else (hunk.added, hunk.removed)
        if _whole_paragraphs(other) > _whole_paragraphs(ours):
            raise RequestError(
                f"the hunk at line {hunk.old_start} also changes {len(other)} lines of"
                f" another paragraph, from {_joined(other)[:80]!r}: name a text of them if"
                " they are ours"
            )
    left = [hunk for hunk in hunks if hunk not in selected]
    return selected, left


def is_shared_record(path: str) -> bool:
    """Return whether a path is a record that several sessions edit at once."""

    return PurePosixPath(path).name in SHARED_RECORDS


def check_paths(paths: Iterable[str], *, whole: bool) -> None:
    """Refuse paths that the shared checkout must not commit.

    Args:
        paths: Requested paths.
        whole: The paths are staged whole, so a shared record is refused too.

    Raises:
        RequestError: For bytecode, a path under ``tmp/``, or a whole shared record.
    """

    for path in paths:
        parts = PurePosixPath(path).parts
        if whole and is_shared_record(path):
            raise RequestError(f"{path} is a shared record: pass --hunks {path}=TEXT")
        if "__pycache__" in parts or path.endswith((".pyc", ".pyo")):
            raise RequestError(f"{path} is bytecode")
        if parts and parts[0] == "tmp":
            raise RequestError(f"{path} is under tmp/, which stays untracked")


def parse_request(argv: Sequence[str]) -> Request:
    """Read the command line into a request.

    Raises:
        RequestError: When a ``--hunks`` value has no text or there is no message.
    """

    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.shared_commit",
        description="Commit our own changes from a private index in the shared checkout.",
    )
    message = parser.add_mutually_exclusive_group(required=True)
    message.add_argument("-m", "--message", help="commit message")
    message.add_argument("-F", "--file", type=Path, help="file that holds the commit message")
    parser.add_argument("--path", action="append", default=[], help="stage a whole path")
    parser.add_argument(
        "--untrack", action="append", default=[], help="remove a path from the index only"
    )
    parser.add_argument(
        "--hunks",
        action="append",
        default=[],
        metavar="FILE=TEXT",
        help="take the hunks of FILE whose changed lines contain TEXT",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the plan only")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository root")
    args = parser.parse_args(argv)
    hunks: dict[str, tuple[str, ...]] = {}
    for item in args.hunks:
        path, sep, text = item.partition("=")
        if not sep or not text.strip():
            raise RequestError(f"--hunks {item!r} needs FILE=TEXT")
        hunks[path] = (*hunks.get(path, ()), text)
    text = args.message if args.message is not None else args.file.read_text(encoding="utf-8")
    root = Path(Git(args.repo).run("rev-parse", "--show-toplevel").strip())
    return Request(
        root=root,
        message=text,
        paths=tuple(args.path),
        untrack=tuple(args.untrack),
        hunks=hunks,
        dry_run=args.dry_run,
    )


def current_branch(git: Git) -> str:
    """Return the full name of the checked-out branch.

    Raises:
        RequestError: When HEAD is detached.
    """

    ref = git.run("symbolic-ref", "-q", "HEAD", check=False).strip()
    if not ref:
        raise RequestError("HEAD is detached: check out the branch first")
    return ref


def stage_record(private: Git, shared: Git, old: str, path: str, texts: Sequence[str]) -> str:
    """Stage the ``OLD`` version of one record plus only the selected hunks.

    Returns:
        A report of the selected hunks and the hunks left behind.
    """

    entry = shared.run("ls-tree", old, "--", path).split()
    if not entry:
        raise RequestError(f"{path} is not tracked at {old[:12]}: pass --path {path}")
    mode = entry[0]
    diff = shared.run(
        "diff",
        "-U0",
        "--no-color",
        "--no-ext-diff",
        "--text",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        old,
        "--",
        path,
    )
    selected, left = select_hunks(parse_hunks(diff), texts)
    base = shared.run("cat-file", "blob", f"{old}:{path}")
    blob = shared.run(
        "hash-object", "-w", "--stdin", stdin=apply_hunks(base, selected)
    ).strip()
    private.run("update-index", "--cacheinfo", f"{mode},{blob},{path}")
    lines = [f"{path}: {len(selected)} hunks ours, {len(left)} left in the working file"]
    lines += [f"  ours at line {hunk.old_start}: {hunk.text()[:100]}" for hunk in selected]
    lines += [f"  left at line {hunk.old_start}: {hunk.text()[:100]}" for hunk in left]
    return "\n".join(lines)


def run_pre_commit_hook(private: Git) -> None:
    """Run the repository's pre-commit hook against the private index.

    Raises:
        RequestError: When the hook fails.
    """

    hook = Path(private.run("rev-parse", "--git-path", "hooks/pre-commit").strip())
    if not hook.is_absolute():
        hook = private.root / hook
    if not os.access(hook, os.X_OK):
        return
    result = subprocess.run(
        [str(hook)],
        cwd=private.root,
        capture_output=True,
        text=True,
        env=private.environment(),
    )
    if result.returncode != 0:
        raise RequestError(f"pre-commit hook failed:\n{result.stdout}{result.stderr}".strip())


def earlier_blobs(shared: Git, old: str, path: str) -> set[str]:
    """Return the blobs of ``path`` in the last ``STALE_DEPTH`` commits that changed it.

    Args:
        shared: Runner of the shared checkout.
        old: Commit whose history we read.
        path: Repository path.

    Returns:
        The old and new blob of each change, without the null blob of an add or a delete.
    """

    output = shared.run(
        "log",
        "--format=",
        "--raw",
        "-z",
        "--no-abbrev",
        "--no-renames",
        f"-n{STALE_DEPTH}",
        old,
        "--",
        path,
    )
    blobs: set[str] = set()
    for token in output.split("\0"):
        meta = token.strip()
        if meta.startswith(":"):
            blobs.update(meta.split()[2:4])
    return blobs - {NULL_SHA}


def is_stale(shared: Git, old: str, path: str, blob: str) -> bool:
    """Return whether a shared entry of ``path`` is stale.

    A stale entry holds an earlier version of the path and differs from the working file. A
    failed read gives ``False``, so the entry stays and the other paths still refresh.

    Args:
        shared: Runner of the shared checkout.
        old: Branch commit before our commit.
        path: Repository path.
        blob: Blob of the shared entry.

    Returns:
        ``True`` when the entry is stale.
    """

    working = shared.root / path
    try:
        if working.is_file() and shared.run("hash-object", "--", path).strip() == blob:
            return False
        return blob in earlier_blobs(shared, old, path)
    except RequestError:
        return False


def refresh_shared_index(shared: Git, old: str, new: str) -> tuple[list[str], list[str]]:
    """Move the entries of the committed paths in the shared index to the new commit.

    An entry moves when it equals ``OLD``, or when ``is_stale`` finds it stale. A conflict
    and a mode change of the ``OLD`` blob are staged work of another session, so they stay.

    Returns:
        The committed paths whose shared entry another session staged, which stay
        unchanged, and the paths whose stale entry moved.
    """

    changes = shared.run("diff-tree", "-r", "-z", "--no-renames", old, new).split("\0")
    entries: dict[str, tuple[str, str]] = {}
    for line in shared.run("ls-files", "-s", "-z").split("\0"):
        if line:
            info, path = line.split("\t", 1)
            mode, sha, stage = info.split()
            entries[path] = (mode, sha) if stage == "0" else ("conflict", stage)
    records: list[str] = []
    kept: list[str] = []
    moved: list[str] = []
    for meta, path in zip(changes[0::2], changes[1::2]):
        if not meta:
            continue
        old_mode, new_mode, old_sha, new_sha, _status = meta.lstrip(":").split()
        before = None if old_sha == NULL_SHA else (old_mode, old_sha)
        after = None if new_sha == NULL_SHA else (new_mode, new_sha)
        entry = entries.get(path)
        if entry == after:
            continue
        if entry != before:
            if (
                entry is None
                or entry[0] == "conflict"
                or entry[1] == old_sha
                or not is_stale(shared, old, path, entry[1])
            ):
                kept.append(path)
                continue
            moved.append(path)
        if after is None:
            records.append(f"0 {NULL_SHA}\t{path}\0")
        else:
            records.append(f"{new_mode} {new_sha}\t{path}\0")
    if records:
        shared.run("update-index", "-z", "--index-info", stdin="".join(records))
    return kept, moved


def commit(request: Request, old: str | None = None) -> str:
    """Make the commit of one request and move the branch to it.

    Args:
        request: The request.
        old: Branch commit to build on. ``None`` reads the branch head.

    Returns:
        The new commit, or ``OLD`` after a dry run.

    Raises:
        RequestError: When the request is unsafe or empty, or a check fails.
        MainMoved: When another session moved the branch first.
    """

    shared = Git(request.root)
    branch = current_branch(shared)
    old = old or shared.run("rev-parse", "--verify", f"{branch}^{{commit}}").strip()
    if not (request.paths or request.untrack or request.hunks):
        raise RequestError("name at least one --path, --untrack, or --hunks")
    check_paths(request.paths, whole=True)
    check_paths(request.hunks, whole=False)
    with tempfile.TemporaryDirectory(prefix="shared-commit-") as folder:
        private = Git(request.root, Path(folder) / "index")
        private.run("read-tree", old)
        if request.paths:
            private.run("add", "-A", "--", *request.paths)
        if request.untrack:
            private.run(
                "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", *request.untrack
            )
        reports = [
            stage_record(private, shared, old, path, texts)
            for path, texts in request.hunks.items()
        ]
        tree = private.run("write-tree").strip()
        if tree == shared.run("rev-parse", f"{old}^{{tree}}").strip():
            raise RequestError("nothing to commit: the tree equals the branch head")
        summary = private.run("diff", "--cached", "--stat=95", old)
        print("\n".join([*reports, summary.rstrip()]))
        if request.dry_run:
            print("dry run: no commit")
            return old
        run_pre_commit_hook(private)
        new = private.run("commit-tree", tree, "-p", old, stdin=request.message).strip()
    if not shared.succeeds("update-ref", branch, new, old):
        raise MainMoved(f"{branch} moved from {old[:12]}: run the command again")
    kept, moved = refresh_shared_index(shared, old, new)
    for path in kept:
        print(f"kept the entry that another session staged for {path}")
    for path in moved:
        print(f"moved the stale entry of {path} to the new commit")
    if request.untrack:
        stray = shared.run(
            "status", "--porcelain", "--untracked-files=all", "--", *request.untrack
        )
        if stray.strip():
            print("warning: no ignore rule covers these paths, so a commit-all adds them:")
            print(stray.rstrip())
    print(f"committed {new[:12]} on {branch.removeprefix('refs/heads/')}")
    return new


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit status."""

    try:
        request = parse_request(sys.argv[1:] if argv is None else argv)
        commit(request)
    except RequestError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    except MainMoved as error:
        print(f"stopped: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
