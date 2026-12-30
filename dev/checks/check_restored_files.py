"""Stop a commit that adds a file whose exact bytes an earlier commit removed.

On December 18, ``615f6e2d6`` folded ``vision/cvat/cvat_shim_support.py`` and
``tests/vision/cvat/test_cvat_shim_http.py`` into ``vision/cvat/cvat_shim.py``. Untracked
copies of both files stayed in the shared checkout. A bulk commit added them again on December
20 and again on December 30. They import modules that no longer exist, so Mypy failed and
pytest could not collect the test file.

The pre-commit hook runs this check on the staged index, also on the private index of
``dev.tools.shared_commit``. Each staged new file of at least ``MIN_BYTES`` bytes must not have
the blob of a file that a commit of ``HEAD`` deleted or renamed away. Small files, such as an
empty ``__init__.py``, often repeat by chance. To commit a restore that we want, set
``IHV_ALLOW_RESTORED_FILES=1``.

Exit status 0 means no staged file restores removed bytes, and 1 lists each restored file with
the newest commit that removed its bytes.
"""

from __future__ import annotations

from collections.abc import Callable
import os
import subprocess
import sys

MIN_BYTES = 512
ALLOW_VARIABLE = "IHV_ALLOW_RESTORED_FILES"

Git = Callable[..., str]


def run_git(*args: str) -> str:
    """Return the standard output of one Git command in the current repository."""

    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def staged_additions(git: Git) -> dict[str, str]:
    """Return the blob of each file that the index adds, by path, without rename pairing."""

    fields = git(
        "diff", "--cached", "--raw", "--no-renames", "--no-abbrev", "-z", "--diff-filter=A"
    )
    parts = fields.split("\0")
    return {
        parts[index + 1]: parts[index].split()[3]
        for index in range(0, len(parts) - 1, 2)
        if parts[index].startswith(":")
    }


def removed_blobs(git: Git) -> dict[str, str]:
    """Return the newest commit of ``HEAD`` history that deleted each blob, by blob."""

    removals: dict[str, str] = {}
    commit = ""
    log = git(
        "log",
        "--format=commit %H %s",
        "--raw",
        "--no-abbrev",
        "--no-renames",
        "--diff-filter=D",
        "HEAD",
    )
    for line in log.splitlines():
        if line.startswith("commit "):
            sha, _, subject = line.removeprefix("commit ").partition(" ")
            commit = f"{sha[:9]} {subject}"
        elif line.startswith(":"):
            removals.setdefault(line.split()[2], commit)
    return removals


def restored_files(git: Git) -> list[tuple[str, str]]:
    """Return each staged path that restores removed bytes, with the newest removing commit."""

    additions = staged_additions(git)
    if not additions:
        return []
    removals = removed_blobs(git)
    return [
        (path, removals[blob])
        for path, blob in sorted(additions.items())
        if blob in removals and int(git("cat-file", "-s", blob)) >= MIN_BYTES
    ]


def main(git: Git = run_git) -> int:
    """Print each restored file and return 1, or return 0 when none or when allowed."""

    if os.environ.get(ALLOW_VARIABLE) == "1":
        return 0
    found = restored_files(git)
    for path, commit in found:
        print(f"{path}: these bytes were removed by {commit}", file=sys.stderr)
    if found:
        print(
            "Each file above restores a removed file. Remove the stale copy, or set "
            f"{ALLOW_VARIABLE}=1 to commit a restore that we want.",
            file=sys.stderr,
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
