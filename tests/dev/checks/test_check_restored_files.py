"""Check the pre-commit guard against a staged file that restores removed bytes."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from dev.checks import check_restored_files

ROOT = Path(__file__).resolve().parents[3]
LARGE = "x = 1\n" * 100


def git(repo: Path, *args: str) -> str:
    """Run one Git command in the test repository and return its output."""

    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a repository whose second commit removed a large and a small file."""

    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "old.py").write_text(LARGE)
    (tmp_path / "__init__.py").write_text("")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "Add the old module")
    git(tmp_path, "rm", "-q", "old.py", "__init__.py")
    git(tmp_path, "commit", "-q", "-m", "Fold the old module away")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(check_restored_files.ALLOW_VARIABLE, raising=False)
    return tmp_path


def test_a_restored_copy_fails_and_names_the_removal(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A staged copy of removed bytes at a new path fails with the removing commit."""

    (repo / "support.py").write_text(LARGE)
    git(repo, "add", "support.py")
    assert check_restored_files.main() == 1
    assert "support.py: these bytes were removed by" in capsys.readouterr().err
    assert (
        "Fold the old module away"
        in check_restored_files.restored_files(check_restored_files.run_git)[0][1]
    )


def test_new_bytes_small_files_and_allowed_restores_pass(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New content and an empty package file pass, and the variable allows a restore."""

    (repo / "new.py").write_text(LARGE + "y = 2\n")
    (repo / "__init__.py").write_text("")
    git(repo, "add", "new.py", "__init__.py")
    assert check_restored_files.main() == 0
    (repo / "old.py").write_text(LARGE)
    git(repo, "add", "old.py")
    assert check_restored_files.main() == 1
    monkeypatch.setenv(check_restored_files.ALLOW_VARIABLE, "1")
    assert check_restored_files.main() == 0


def test_the_pre_commit_hook_runs_the_guard_before_the_manifest_check() -> None:
    """The hook stops a commit on a restored file also when it stages no manifest."""

    hook = (ROOT / ".githooks/pre-commit").read_text()
    guard = hook.index("-m dev.checks.check_restored_files")
    assert guard < hook.index('if [[ "${#manifest_args[@]}" -eq 0 ]]')
