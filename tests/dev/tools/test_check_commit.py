"""Behavior of the clean-worktree check: what it checks, links, reports, and removes."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import shutil
import subprocess
import tempfile

import pytest

from dev.tools import check_commit
from tests.support.git_repository_support import isolated_git_repository

MAKEFILE = (
    "show:\n\tcat value.txt\n"
    "fail:\n\t@echo broken; exit 3\n"
    "envs:\n\ttest -L .venv && test -L web/node_modules && echo linked\n"
    'status:\n\ttest -z "$$GIT_INDEX_FILE" && echo clean\n'
    'tools:\n\t@echo "$(PRETTIER)|$(MARKDOWNLINT)|$(PYTHON)|$$IHV_DIR"\n'
    'mypycache:\n\t@echo "$$MYPY_CACHE_DIR"\n'
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a committed repository with make targets and two environment folders."""

    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo",
        {
            "Makefile": MAKEFILE,
            "value.txt": "committed\n",
            "web/package.json": "{}\n",
            ".gitignore": ".venv/\nnode_modules/\n",
        },
    )
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-C",
            str(root),
            "commit",
            "-q",
            "-m",
            "base",
        ],
        check=True,
    )
    (root / ".venv").mkdir()
    (root / "web/node_modules").mkdir()
    return root


@pytest.fixture
def base() -> Iterator[Path]:
    """Return a short folder for worktrees, because the test temporary folder can be long."""

    folder = Path(tempfile.mkdtemp(prefix="cc-", dir="/tmp"))
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def run(
    repo: Path, base: Path, tmp_path: Path, *targets: str, ihv: Path | None = None
) -> tuple[int, list[str]]:
    """Check HEAD of the repository and return the status and the printed lines.

    ``ihv`` stands in for the IHV checkout, by default a folder that is not the repository.
    """

    lines: list[str] = []
    status = check_commit.check(
        repo,
        "HEAD",
        targets,
        base=base,
        log_dir=tmp_path / "logs",
        out=lines.append,
        ihv=ihv or tmp_path / "ihv",
    )
    return status, lines


def test_the_check_reads_the_commit_not_the_working_file(
    repo: Path, base: Path, tmp_path: Path
) -> None:
    """An uncommitted edit in the main checkout does not reach the checked tree."""

    (repo / "value.txt").write_text("edited\n", encoding="utf-8")

    status, lines = run(repo, base, tmp_path, "show")

    assert status == 0
    assert lines[0].startswith("show rc=0 ")
    assert lines[0].endswith(" committed")


def test_a_failed_target_fails_the_check_and_keeps_its_log(
    repo: Path, base: Path, tmp_path: Path
) -> None:
    """The next target still runs, and the log of the failed one stays for reading."""

    status, lines = run(repo, base, tmp_path, "fail", "show")

    assert status == 1
    assert lines[0].startswith("fail rc=2 ")
    assert lines[1].startswith("show rc=0 ")
    assert "broken" in (tmp_path / "logs/fail.log").read_text(encoding="utf-8")


def test_environment_folders_are_linked(repo: Path, base: Path, tmp_path: Path) -> None:
    """The worktree reaches the main checkout's ``.venv`` and ``node_modules`` by links."""

    status, lines = run(repo, base, tmp_path, "envs")

    assert status == 0
    assert lines[0].endswith(" linked")


def test_the_worktree_is_removed_after_the_check(
    repo: Path, base: Path, tmp_path: Path
) -> None:
    """No worktree and no temporary folder stay after the check."""

    run(repo, base, tmp_path, "show")

    worktrees = subprocess.run(
        ["git", "-C", str(repo), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert worktrees.count("worktree ") == 1
    assert list(base.iterdir()) == []


def test_a_private_index_does_not_reach_the_targets(
    repo: Path, base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``GIT_INDEX_FILE`` of a private index commit does not change Git in the worktree."""

    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "missing-index"))

    status, lines = run(repo, base, tmp_path, "status")

    assert status == 0
    assert lines[0].endswith(" clean")


def test_the_flags_of_an_outer_make_do_not_reach_the_targets(
    repo: Path, base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A check that a make target starts runs each target as a top-level make."""

    monkeypatch.setenv("MAKEFLAGS", "nw")
    monkeypatch.setenv("MAKELEVEL", "1")

    status, lines = run(repo, base, tmp_path, "show")

    assert status == 0
    assert lines[0].endswith(" committed")


def test_a_long_worktree_path_stops_before_any_change(repo: Path, tmp_path: Path) -> None:
    """A base folder too long for the PostgreSQL test socket stops the check with a reason."""

    long_base = tmp_path / ("x" * 80)
    long_base.mkdir()

    with pytest.raises(check_commit.SetupError, match="too long"):
        run(repo, long_base, tmp_path, "show")

    assert list(long_base.iterdir()) == []


def test_an_unknown_commit_exits_2(
    repo: Path, base: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command exits 2 with a reason when Git cannot find the commit."""

    status = check_commit.main(
        ["--repo", str(repo), "--base", str(base), "--commit", "no-such-ref", "show"]
    )

    assert status == 2
    assert "check_commit:" in capsys.readouterr().err


def test_another_repository_gets_the_ihv_folder_and_each_missing_tool(
    repo: Path, base: Path, tmp_path: Path
) -> None:
    """mcp and coder keep no tools: ``IHV_DIR`` and each IHV tool reach their make."""

    (repo / ".venv").rmdir()
    ihv = tmp_path / "ihv"

    status, lines = run(repo, base, tmp_path, "tools", ihv=ihv)

    assert status == 0
    assert lines[0].endswith(
        f" {ihv}/node_modules/.bin/prettier|{ihv}/node_modules/.bin/markdownlint-cli2"
        f"|{ihv}/.venv/bin/python|{ihv}"
    )


def test_a_tool_of_the_checkout_itself_stays(repo: Path, base: Path, tmp_path: Path) -> None:
    """A checkout with its own ``.venv`` keeps its Python, and still gets ``IHV_DIR``."""

    ihv = tmp_path / "ihv"

    status, lines = run(repo, base, tmp_path, "tools", ihv=ihv)

    assert status == 0
    assert lines[0].endswith(f"/.bin/markdownlint-cli2||{ihv}")


def test_ihv_itself_gets_no_tool_variables(
    repo: Path, base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A check of the IHV checkout adds no make variable and no ``IHV_DIR``."""

    monkeypatch.delenv("IHV_DIR", raising=False)

    status, lines = run(repo, base, tmp_path, "tools", ihv=repo)

    assert status == 0
    assert lines[0].endswith(" |||")


def test_the_checks_of_a_checkout_share_its_mypy_cache(
    repo: Path, base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each worktree reads one warm Mypy cache of the main checkout, unless we name another."""

    monkeypatch.delenv("MYPY_CACHE_DIR", raising=False)
    status, lines = run(repo, base, tmp_path, "mypycache")

    assert status == 0
    assert lines[0].endswith(f" {repo.resolve()}/.mypy_cache/check-commit")

    monkeypatch.setenv("MYPY_CACHE_DIR", str(tmp_path / "ours"))
    status, lines = run(repo, base, tmp_path, "mypycache")

    assert status == 0
    assert lines[0].endswith(f" {tmp_path / 'ours'}")
