"""Run make targets on a clean worktree of one commit, with our environment folders linked.

A check of the working tree can pass on files that the commit does not hold, such as a new file
that is not tracked yet, or another session's edit in the shared checkout. This command checks
the commit itself. It adds a detached worktree of the commit, links the environment folders of
the main checkout into it, runs each make target there, and removes the worktree.

The environment folders are each ``.venv`` and ``node_modules`` folder of the main checkout
that sits in a folder with tracked files, such as ``map/.venv`` for ``make test-dagster``. The
worktree path stays short, because tests start PostgreSQL with a Unix socket below the
worktree's ``tmp/``, and macOS limits a socket path to 103 bytes. Git variables of a private
index, such as ``GIT_INDEX_FILE``, do not reach the targets. The checks of one checkout share
the Mypy cache ``.mypy_cache/check-commit`` of its main checkout, unless ``MYPY_CACHE_DIR`` is
set. A new worktree has no cache, and a cold run of the IHV Mypy gate takes about 29 s instead
of 1 s. Mypy replaces each cache file whole and checks the hash of a source at a new path, so a
shared cache can miss but cannot pass a changed file.

Run it from the repository root::

    python3 -m dev.tools.check_commit lint test
    python3 -m dev.tools.check_commit --commit 5183c212d lint
    python3 -m dev.tools.check_commit --repo ../mcp lint test

``--repo`` checks a commit of another repository, such as ``mcp`` or ``coder``. Its make gets
``IHV_DIR``, the IHV checkout, because ``mcp`` reads the IHV tools there and its default
``../ihv`` is not beside the worktree. Each IHV tool that the checkout lacks, Prettier and
markdownlint without ``node_modules`` and Python without ``.venv``, reaches make as the
variable ``PRETTIER``, ``MARKDOWNLINT``, or ``PYTHON``.

It prints one line for each target: its exit status, its time, and the last line of its log.
It writes each log to ``--log-dir``. It exits 0 when each target passes, 1 when a target fails,
and 2 when it cannot set up the worktree.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import time

SOCKET_LIMIT = 103
SOCKET_TAIL = "/tmp/ihv-pg-xxxxxxxx/.s.PGSQL.5432"
ENVIRONMENT_NAMES = (".venv", "node_modules")
MYPY_CACHE = ".mypy_cache/check-commit"
IHV_ROOT = Path(__file__).resolve().parents[2]
# The IHV tool of each make variable, below the IHV checkout.
IHV_TOOLS = {
    "PRETTIER": "node_modules/.bin/prettier",
    "MARKDOWNLINT": "node_modules/.bin/markdownlint-cli2",
    "PYTHON": ".venv/bin/python",
}
# Variables of an outer make. With them a target runs as a sub-make, which prints directory
# lines, and an outer ``make -n`` would make each check a dry run that passes.
MAKE_VARIABLES = frozenset(
    {"MAKEFLAGS", "MFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MAKEOVERRIDES"}
)


class SetupError(Exception):
    """The worktree for the check cannot be made."""


def clean_environment() -> dict[str, str]:
    """Return our environment without the repository variables of Git and of an outer make.

    ``git rev-parse --local-env-vars`` names the Git variables. A private index commit sets
    ``GIT_INDEX_FILE``, and a target that runs Git would read that index instead of its own.
    Without ``MAKE_VARIABLES``, each target runs as a top-level make, also when a make target
    starts the check, as ``make test`` does in CI.
    """

    names = set(
        subprocess.run(
            ["git", "rev-parse", "--local-env-vars"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    )
    names |= MAKE_VARIABLES
    return {key: value for key, value in os.environ.items() if key not in names}


def git(root: Path, *args: str, env: dict[str, str]) -> str:
    """Run Git in a checkout and return its standard output, or raise ``SetupError``."""

    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, env=env
    )
    if result.returncode:
        raise SetupError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def environments(root: Path, env: dict[str, str]) -> list[str]:
    """Return the environment folders of the main checkout, relative to its root.

    Args:
        root: Main checkout.
        env: Environment for Git.

    Returns:
        Each existing ``.venv`` and ``node_modules`` folder in a folder with tracked files, in
        name order.
    """

    folders = {PurePosixPath(".")}
    for line in git(root, "ls-files", "-z", env=env).split("\0"):
        if line:
            folders.update(PurePosixPath(line).parents)
    found = [
        (folder / name).as_posix()
        for folder in folders
        for name in ENVIRONMENT_NAMES
        if (root / folder / name).is_dir()
    ]
    return sorted(found)


def tool_variables(root: Path, ihv: Path) -> list[str]:
    """Return the make variables that give a checkout other than IHV the tools it lacks."""

    if root.resolve() == ihv.resolve():
        return []
    return [
        f"{name}={ihv / tool}"
        for name, tool in IHV_TOOLS.items()
        if not (root / tool.split("/")[0]).is_dir()
    ]


def run_target(
    tree: Path,
    target: str,
    log: Path,
    env: dict[str, str],
    variables: Sequence[str] = (),
) -> tuple[int, float]:
    """Run one make target in the worktree, write its log, and return its status and time."""

    start = time.monotonic()
    with log.open("wb") as output:
        status = subprocess.run(
            ["make", target, *variables],
            cwd=tree,
            stdout=output,
            stderr=subprocess.STDOUT,
            env=env,
        ).returncode
    return status, time.monotonic() - start


def last_line(log: Path) -> str:
    """Return the last line of a log that holds text."""

    lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    return lines[-1].strip() if lines else ""


def check(
    root: Path,
    commit: str,
    targets: Sequence[str],
    *,
    base: Path,
    log_dir: Path,
    out: Callable[[str], object] = print,
    ihv: Path = IHV_ROOT,
) -> int:
    """Check one commit with make targets in a worktree, and return the exit status.

    Args:
        root: Main checkout.
        commit: Commit to check.
        targets: Make targets, run in order. A failed target does not stop the next one.
        base: Folder for the temporary worktree.
        log_dir: Folder for one log for each target.
        out: Function that prints one result line.
        ihv: The IHV checkout, whose tools a checkout of another repository gets.

    Returns:
        0 when each target passes, and 1 when a target fails.

    Raises:
        SetupError: Git cannot make the worktree, or its path is too long for the socket.
    """

    env = clean_environment()
    env.setdefault("MYPY_CACHE_DIR", str(root.resolve() / MYPY_CACHE))
    variables = tool_variables(root, ihv)
    if root.resolve() != ihv.resolve():
        env["IHV_DIR"] = str(ihv)
    full = git(
        root, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}", env=env
    ).strip()
    holder = Path(tempfile.mkdtemp(prefix="ihv-check-", dir=base))
    tree = holder / "t"
    if len(str(tree)) + len(SOCKET_TAIL) > SOCKET_LIMIT:
        holder.rmdir()
        raise SetupError(
            f"{tree} is too long: the PostgreSQL test socket below it would pass "
            f"{SOCKET_LIMIT} bytes. Pass --base with a shorter folder, such as /tmp."
        )
    log_dir.mkdir(parents=True, exist_ok=True)
    try:
        git(root, "worktree", "add", "--detach", str(tree), full, env=env)
        for folder in environments(root, env):
            if not (tree / folder).exists():
                (tree / folder).symlink_to(root / folder)
        status = 0
        for target in targets:
            log = log_dir / f"{target}.log"
            code, seconds = run_target(tree, target, log, env, variables)
            out(f"{target} rc={code} {seconds:.0f}s {last_line(log)}")
            status = status or int(code != 0)
        return status
    finally:
        removed = subprocess.run(
            ["git", "-C", str(root), "worktree", "remove", "--force", str(tree)],
            capture_output=True,
            env=env,
        )
        if removed.returncode == 0:
            shutil.rmtree(holder, ignore_errors=True)
        else:
            out(f"warning: could not remove the worktree {tree}")


def main(argv: Sequence[str] | None = None) -> int:
    """Check a commit with make targets, and return the exit status."""

    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.check_commit",
        description="Run make targets on a clean worktree of one commit.",
    )
    parser.add_argument("targets", nargs="+", help="make targets, such as lint and test")
    parser.add_argument("--commit", default="HEAD", help="commit to check (default HEAD)")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="main checkout")
    parser.add_argument(
        "--base", type=Path, default=Path("/tmp"), help="folder for the worktree (short)"
    )
    parser.add_argument(
        "--log-dir", type=Path, help="folder for the logs (default tmp/check-commit/<commit>)"
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        env = clean_environment()
        root = Path(git(args.repo, "rev-parse", "--show-toplevel", env=env).strip())
        short = git(root, "rev-parse", "--short", args.commit, env=env).strip()
        log_dir = args.log_dir or root / "tmp" / "check-commit" / short
        return check(root, args.commit, args.targets, base=args.base, log_dir=log_dir)
    except SetupError as error:
        print(f"check_commit: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
