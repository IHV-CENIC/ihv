"""Build temporary Git repositories that no outer Git environment can reach.

Git exports repository variables such as ``GIT_INDEX_FILE`` to hooks, and our commits from a
private index set it too. A test that inherits one of them and runs ``git add`` writes into
the outer index instead of its own repository.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
import subprocess

import pytest

GitRepository = Callable[[Path, Mapping[str, str]], Path]

__all__ = ["GitRepository", "isolated_git_repository"]


def isolated_git_repository(monkeypatch: pytest.MonkeyPatch) -> GitRepository:
    """Clear the repository variables of Git for this test and return a repository factory.

    ``git rev-parse --local-env-vars`` names the variables, so the list follows Git. The
    factory writes each file, creating parent folders, and stages every file with
    ``git add -f``, so no global ignore rule drops one.

    Args:
        monkeypatch: Fixture that restores the variables after the test.

    Returns:
        A function of the repository root and its files that returns the root.
    """

    names = subprocess.run(
        ["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True
    ).stdout.split()
    for name in names:
        monkeypatch.delenv(name, raising=False)

    def create(root: Path, files: Mapping[str, str]) -> Path:
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        subprocess.run(["git", "-C", str(root), "add", "-f", "--", *files], check=True)
        return root

    return create
