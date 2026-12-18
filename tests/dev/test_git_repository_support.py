"""Keep temporary test repositories out of the Git state of the process that runs the tests."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from tests.support.git_repository_support import isolated_git_repository


def test_a_temporary_repository_never_writes_an_outer_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stage into the new repository even when a hook or a private commit sets the index."""

    outer_index = tmp_path / "outer-index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(outer_index))
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path / "outer-tree"))

    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo", {"a space.py": "pass\n", ".venv/kept.py": "pass\n"}
    )

    assert not outer_index.exists()
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    assert tracked.split(b"\0")[:-1] == [b".venv/kept.py", b"a space.py"]
