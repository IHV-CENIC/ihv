"""Read a file from a commit, and apply a manifest from a commit, never from the working tree.

Usage::

    python3 -m k8s.dev.apply_committed show [--ref REV] PATH
    python3 -m k8s.dev.apply_committed apply [--ref REV] [-n NAMESPACE] PATH [PATH ...]

Other sessions edit files in our shared checkout. ``kubectl apply -f FILE`` puts their
uncommitted edits live with ours. This command reads each file with ``git show REV:PATH``
from the repository that holds the path, so only a committed file goes live. ``show`` prints
the file, for a script that changes it before its own apply. ``apply`` reads each file first,
then pipes them in order to ``kubectl apply -f -``, and stops at the first failure. Both warn
on standard error when the working file differs from the commit, because that edit does not
go live. A relative path is relative to the current folder.

The module uses only the standard library and runs on Python 3.9, so a shell script can run
the file by its path from any folder, also with the system Python of macOS.

Exit status: 0 when each file is read and applied, 1 when an apply fails, 2 when the revision
or a path cannot be read.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
from typing import Optional

# Scripts can run this file with the system Python 3.9 of macOS, which has no "str | None" at
# run time. The annotations below are strings, so only this alias needs Optional.
Runner = Callable[[Sequence[str], Optional[str]], subprocess.CompletedProcess[str]]


def run_command(
    args: Sequence[str], stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run one command with text input and captured output."""

    return subprocess.run(list(args), input=stdin, capture_output=True, text=True, check=False)


class NotCommitted(LookupError):
    """A revision or a path that the repository cannot give."""


@dataclass(frozen=True)
class Committed:
    """One file as a commit holds it."""

    path: str
    repo: Path
    commit: str
    text: str
    differs: bool

    def warn(self) -> None:
        """Print a warning on standard error when the working file differs from the commit."""

        if self.differs:
            print(
                f"Warning: the working file {self.path} differs from {self.commit[:12]}. "
                "We use the committed file.",
                file=sys.stderr,
            )


def _first_line(text: str) -> str:
    """Return the first line of an error output."""

    return text.strip().splitlines()[0] if text.strip() else "no output"


def show(repo: str | Path, commit: str, path: str, *, run: Runner = run_command) -> str:
    """Return the text of one file at a commit.

    Raises:
        NotCommitted: If the commit does not hold the path.
    """

    result = run(["git", "-C", str(repo), "show", f"{commit}:{path}"], None)
    if result.returncode != 0:
        raise NotCommitted(f"{path} is not in {commit}: {_first_line(result.stderr)}")
    return result.stdout


def resolve(repo: Path, ref: str, *, run: Runner = run_command) -> str:
    """Return the full hash of the commit that a revision names.

    Raises:
        NotCommitted: If the revision names no commit.
    """

    result = run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], None
    )
    commit = result.stdout.strip()
    if result.returncode != 0 or not commit:
        raise NotCommitted(f"{ref} is not a commit in {repo}.")
    return commit


def locate(
    path: str | Path, repo: str | Path | None = None, *, run: Runner = run_command
) -> tuple[Path, str]:
    """Return the top of the repository that holds a path, and the path relative to it.

    Without ``repo``, the repository is the one that holds the path, and a relative path is
    relative to the current folder. With ``repo``, a relative path is relative to it.

    Raises:
        NotCommitted: If no repository holds the path.
    """

    given = Path(path)
    base = Path(repo) if repo is not None else Path.cwd()
    absolute = given if given.is_absolute() else base / given
    folder = Path(repo) if repo is not None else absolute.parent
    while not folder.is_dir() and folder != folder.parent:
        folder = folder.parent
    result = run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], None)
    if result.returncode != 0 or not result.stdout.strip():
        raise NotCommitted(f"No repository holds {path}: {_first_line(result.stderr)}")
    top = Path(result.stdout.strip())
    # The real path of the folder, so that a link such as /tmp -> /private/tmp gives no "..".
    relative = os.path.relpath(
        os.path.join(os.path.realpath(absolute.parent), absolute.name), os.path.realpath(top)
    )
    if relative == os.curdir or relative.split(os.sep)[0] == os.pardir:
        raise NotCommitted(f"{path} is outside the repository {top}.")
    return top, Path(relative).as_posix()


def read_committed(
    path: str | Path,
    ref: str = "HEAD",
    *,
    repo: str | Path | None = None,
    run: Runner = run_command,
) -> Committed:
    """Return one file at the commit of a revision, and whether its working file differs.

    Raises:
        NotCommitted: If no repository holds the path, the revision names no commit, or the
            commit does not hold the path.
    """

    top, relative = locate(path, repo, run=run)
    commit = resolve(top, ref, run=run)
    text = show(top, commit, relative, run=run)
    try:
        differs = (top / relative).read_text(encoding="utf-8") != text
    except (OSError, UnicodeDecodeError):
        differs = True
    return Committed(relative, top, commit, text, differs)


def apply(
    paths: Sequence[str],
    ref: str,
    namespace: str | None,
    *,
    run: Runner = run_command,
) -> int:
    """Apply each committed file in order, and return the exit status.

    Raises:
        NotCommitted: If a file cannot be read. Nothing is applied then.
    """

    files = [read_committed(path, ref, run=run) for path in paths]
    scope = ["-n", namespace] if namespace else []
    for committed in files:
        committed.warn()
        result = run(["kubectl", *scope, "apply", "-f", "-"], committed.text)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        if result.returncode != 0:
            print(
                f"kubectl apply of {committed.path} failed. Later files were not applied.",
                file=sys.stderr,
            )
            return 1
    return 0


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line."""

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("show", help="print one file from the commit")
    shown.add_argument("path")
    applied = commands.add_parser("apply", help="apply each manifest from the commit")
    applied.add_argument("-n", "--namespace", help="namespace for kubectl")
    applied.add_argument("paths", nargs="+", metavar="PATH")
    for command in (shown, applied):
        command.add_argument("--ref", default="HEAD", help="revision to read (default HEAD)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, run: Runner = run_command) -> int:
    """Run the command line, and return the exit status."""

    args = parse_args(argv)
    try:
        if args.command == "apply":
            return apply(args.paths, args.ref, args.namespace, run=run)
        committed = read_committed(args.path, args.ref, run=run)
    except NotCommitted as error:
        print(error, file=sys.stderr)
        return 2
    committed.warn()
    sys.stdout.write(committed.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
