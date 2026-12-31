"""Behavior of the private-index commit command for the shared checkout."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from dev.tools import shared_commit
from tests.support.git_repository_support import isolated_git_repository
from tests.support.shell_script_test_support import write_executable

TODO_TEXT = "# TODO\n\n- [ ] first item\n\nkeep\n\n- [ ] second item\n\nend\n"
CHANGELOG_TEXT = "# Changelog\n\n## 2026-12-22\n\n- An older entry.\n"


def git(root: Path, *args: str) -> str:
    """Run Git in the test repository and return its standard output."""

    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a repository on ``main`` with records, code, and an ignored scratch folder."""

    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo",
        {
            "TODO.md": TODO_TEXT,
            "CHANGELOG.md": CHANGELOG_TEXT,
            "code.py": "VALUE = 1\n",
            "other.py": "OTHER = 1\n",
            ".gitignore": "tmp/\n",
            "tmp/tasks/old/README.md": "record\n",
            "tmp/tasks/old/run.log": "log\n",
        },
    )
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "checkout", "-q", "-b", "main")
    git(root, "commit", "-q", "-m", "base")
    return root


def run(root: Path, *args: str, message: str = "Commit our change") -> int:
    """Run the command against the test repository with a message."""

    return shared_commit.main(["--repo", str(root), "-m", message, *args])


def head_file(root: Path, path: str) -> str:
    """Return a file's text at ``main``."""

    return git(root, "show", f"main:{path}")


def test_commits_named_paths_and_only_our_record_hunks(repo: Path) -> None:
    """A commit takes our whole paths and our record hunk, and leaves foreign edits."""

    (repo / "code.py").write_text("VALUE = 2\n", encoding="utf-8")
    (repo / "TODO.md").write_text(
        TODO_TEXT.replace("- [ ] first item", "- [x] first item, ours").replace(
            "- [ ] second item", "- [ ] second item, foreign"
        ),
        encoding="utf-8",
    )
    (repo / "other.py").write_text("OTHER = 2\n", encoding="utf-8")
    git(repo, "add", "other.py")
    old = git(repo, "rev-parse", "main").strip()

    assert run(repo, "--path", "code.py", "--hunks", "TODO.md=first item, ours") == 0

    assert git(repo, "rev-parse", "main~1").strip() == old
    assert head_file(repo, "code.py") == "VALUE = 2\n"
    assert head_file(repo, "TODO.md") == TODO_TEXT.replace(
        "- [ ] first item", "- [x] first item, ours"
    )
    assert head_file(repo, "other.py") == "OTHER = 1\n"
    assert git(repo, "diff", "--cached", "--name-only").split() == ["other.py"]
    assert "second item, foreign" in (repo / "TODO.md").read_text(encoding="utf-8")


def test_a_hunk_text_may_wrap_across_lines(repo: Path) -> None:
    """Whitespace and line breaks in the hunk text match a reflowed paragraph."""

    (repo / "CHANGELOG.md").write_text(
        CHANGELOG_TEXT.replace(
            "## 2026-12-22\n\n", "## 2026-12-22\n\n- A new entry that\n  wraps.\n\n"
        ),
        encoding="utf-8",
    )

    assert run(repo, "--hunks", "CHANGELOG.md=new entry that wraps") == 0

    assert "- A new entry that\n  wraps.\n" in head_file(repo, "CHANGELOG.md")


def test_keeps_a_record_that_another_session_staged(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A record staged by another session keeps its staged entry, with a warning."""

    staged = TODO_TEXT.replace("keep", "keep, staged by a peer")
    (repo / "TODO.md").write_text(staged, encoding="utf-8")
    git(repo, "add", "TODO.md")
    (repo / "TODO.md").write_text(
        staged.replace("- [ ] first item", "- [x] first item, ours"), encoding="utf-8"
    )
    staged_blob = git(repo, "ls-files", "-s", "TODO.md").split()[1]

    assert run(repo, "--hunks", "TODO.md=first item, ours") == 0

    assert head_file(repo, "TODO.md") == TODO_TEXT.replace(
        "- [ ] first item", "- [x] first item, ours"
    )
    assert git(repo, "ls-files", "-s", "TODO.md").split()[1] == staged_blob
    assert "TODO.md" in capsys.readouterr().out


def test_moves_a_stale_entry_of_an_earlier_commit_forward(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An entry that holds the file of an earlier commit is stale, so it moves to the commit.

    A commit that skipped this refresh left it behind. Kept, it would make a plain
    ``git commit`` revert the file to that earlier commit.
    """

    base_blob = git(repo, "ls-files", "-s", "TODO.md").split()[1]
    second = TODO_TEXT.replace("keep", "keep, second")
    (repo / "TODO.md").write_text(second, encoding="utf-8")
    git(repo, "commit", "-q", "-am", "second")
    git(repo, "update-index", "--cacheinfo", f"100644,{base_blob},TODO.md")
    (repo / "TODO.md").write_text(
        second.replace("- [ ] first item", "- [x] first item, ours"), encoding="utf-8"
    )

    assert run(repo, "--hunks", "TODO.md=first item, ours") == 0

    head_blob = git(repo, "rev-parse", "main:TODO.md").strip()
    assert git(repo, "ls-files", "-s", "TODO.md").split()[1] == head_blob
    assert git(repo, "diff", "--cached", "--name-only") == ""
    assert "moved the stale entry of TODO.md" in capsys.readouterr().out


def test_keeps_an_earlier_version_that_the_working_file_also_holds(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A revert staged with its working file, such as a ``git checkout``, stays in place."""

    second = TODO_TEXT.replace("keep", "keep, second").replace("end", "end, second")
    (repo / "TODO.md").write_text(second, encoding="utf-8")
    git(repo, "commit", "-q", "-am", "second")
    git(repo, "checkout", "HEAD~1", "--", "TODO.md")
    base_blob = git(repo, "ls-files", "-s", "TODO.md").split()[1]

    assert run(repo, "--hunks", "TODO.md=keep") == 0

    assert head_file(repo, "TODO.md") == TODO_TEXT.replace("end", "end, second")
    assert git(repo, "ls-files", "-s", "TODO.md").split()[1] == base_blob
    assert "kept the entry that another session staged for TODO.md" in capsys.readouterr().out


def test_says_nothing_of_an_entry_that_already_holds_the_commit(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An entry staged with the same text as our commit needs no move and no warning."""

    ours = TODO_TEXT.replace("- [ ] first item", "- [x] first item, ours")
    (repo / "TODO.md").write_text(ours, encoding="utf-8")
    git(repo, "add", "TODO.md")

    assert run(repo, "--hunks", "TODO.md=first item, ours") == 0

    assert git(repo, "diff", "--cached", "--name-only") == ""
    output = capsys.readouterr().out
    assert "kept the entry" not in output
    assert "moved the stale entry" not in output


def test_keeps_a_mode_change_that_another_session_staged(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A staged mode change of the committed file is work of another session, so it stays."""

    git(repo, "update-index", "--chmod=+x", "code.py")
    (repo / "code.py").write_text("print('ours')\n", encoding="utf-8")

    assert run(repo, "--path", "code.py") == 0

    assert git(repo, "ls-files", "-s", "code.py").split()[0] == "100755"
    assert "kept the entry that another session staged for code.py" in capsys.readouterr().out


def test_a_failed_history_read_keeps_the_entry(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Git read that fails after the branch moved keeps that entry, and the commit stands."""

    base_blob = git(repo, "ls-files", "-s", "TODO.md").split()[1]
    second = TODO_TEXT.replace("keep", "keep, second")
    (repo / "TODO.md").write_text(second, encoding="utf-8")
    git(repo, "commit", "-q", "-am", "second")
    git(repo, "update-index", "--cacheinfo", f"100644,{base_blob},TODO.md")
    (repo / "TODO.md").write_text(
        second.replace("- [ ] first item", "- [x] first item, ours"), encoding="utf-8"
    )

    def fail(*_args: object) -> set[str]:
        """Fail as a Git read that a filter or a permission stops."""

        raise shared_commit.RequestError("git log: failed")

    monkeypatch.setattr(shared_commit, "earlier_blobs", fail)

    assert run(repo, "--hunks", "TODO.md=first item, ours") == 0

    assert git(repo, "ls-files", "-s", "TODO.md").split()[1] == base_blob
    output = capsys.readouterr().out
    assert "kept the entry that another session staged for TODO.md" in output
    assert "committed" in output


def test_untrack_keeps_the_working_files(repo: Path) -> None:
    """Untracking removes paths from the commit and the shared index, not from the disk."""

    assert run(repo, "--untrack", "tmp") == 0

    assert git(repo, "ls-tree", "-r", "--name-only", "main", "--", "tmp") == ""
    assert git(repo, "ls-files", "--", "tmp") == ""
    assert (repo / "tmp/tasks/old/run.log").read_text(encoding="utf-8") == "log\n"
    assert git(repo, "status", "--porcelain") == ""


def test_a_removed_working_file_is_committed_as_a_deletion(repo: Path) -> None:
    """A whole path that no longer exists leaves the commit."""

    (repo / "code.py").unlink()

    assert run(repo, "--path", "code.py") == 0

    assert git(repo, "ls-tree", "--name-only", "main", "--", "code.py") == ""
    assert git(repo, "ls-files", "--", "code.py") == ""


@pytest.mark.parametrize(
    "args",
    [
        ("--path", "TODO.md"),
        ("--path", "sub/CHANGELOG.md"),
        ("--path", "__pycache__/code.cpython-314.pyc"),
        ("--hunks", "TODO.md=no such text"),
        ("--hunks", "new.md=anything"),
        ("--hunks", "TODO.md"),
        ("--path", "tmp/tasks/old/README.md"),
    ],
    ids=["record", "area-record", "bytecode", "no-match", "untracked", "no-text", "scratch"],
)
def test_refuses_unsafe_or_empty_requests(repo: Path, args: tuple[str, ...]) -> None:
    """Shared records as whole paths, bytecode, ``tmp/`` paths, and bad hunk texts stop."""

    (repo / "TODO.md").write_text(TODO_TEXT + "\nmore\n", encoding="utf-8")
    (repo / "tmp/tasks/old/README.md").write_text("changed\n", encoding="utf-8")
    (repo / "sub").mkdir()
    (repo / "sub/CHANGELOG.md").write_text("x\n", encoding="utf-8")
    (repo / "__pycache__").mkdir()
    (repo / "__pycache__/code.cpython-314.pyc").write_bytes(b"\0")
    (repo / "new.md").write_text("anything\n", encoding="utf-8")
    old = git(repo, "rev-parse", "main").strip()

    assert run(repo, *args) == 1

    assert git(repo, "rev-parse", "main").strip() == old


def test_nothing_to_commit_creates_no_commit(repo: Path) -> None:
    """A request whose tree equals main's tree stops without an empty commit."""

    old = git(repo, "rev-parse", "main").strip()

    assert run(repo, "--path", "code.py") == 1

    assert git(repo, "rev-parse", "main").strip() == old


def test_dry_run_reports_and_changes_nothing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A dry run prints the selected hunk and leaves main and the index unchanged."""

    (repo / "TODO.md").write_text(
        TODO_TEXT.replace("- [ ] first item", "- [x] first item, ours"), encoding="utf-8"
    )
    old = git(repo, "rev-parse", "main").strip()

    assert run(repo, "--dry-run", "--hunks", "TODO.md=first item, ours") == 0

    assert git(repo, "rev-parse", "main").strip() == old
    assert git(repo, "diff", "--cached", "--name-only") == ""
    assert "first item, ours" in capsys.readouterr().out


def test_stops_when_main_moved_after_the_read(repo: Path) -> None:
    """The compare-and-swap of main fails when another commit landed after the read."""

    stale = git(repo, "rev-parse", "main").strip()
    (repo / "other.py").write_text("OTHER = 3\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "peer")
    moved = git(repo, "rev-parse", "main").strip()
    (repo / "code.py").write_text("VALUE = 2\n", encoding="utf-8")
    request = shared_commit.parse_request(
        ["--repo", str(repo), "-m", "late", "--path", "code.py"]
    )

    with pytest.raises(shared_commit.MainMoved):
        shared_commit.commit(request, old=stale)

    assert git(repo, "rev-parse", "main").strip() == moved


def test_the_pre_commit_hook_reads_the_private_index(repo: Path) -> None:
    """A failing pre-commit hook stops the commit before main moves."""

    hooks = repo / ".githooks"
    hooks.mkdir()
    hook = hooks / "pre-commit"
    write_executable(
        hook,
        "#!/bin/sh\n"
        "git diff --cached --name-only | grep -q code.py || exit 0\n"
        "git show :code.py | grep -q BAD && exit 1\n"
        "exit 0\n",
    )
    git(repo, "config", "core.hooksPath", ".githooks")
    (repo / "code.py").write_text("BAD = 1\n", encoding="utf-8")
    old = git(repo, "rev-parse", "main").strip()

    assert run(repo, "--path", "code.py") == 1
    assert git(repo, "rev-parse", "main").strip() == old

    (repo / "code.py").write_text("GOOD = 1\n", encoding="utf-8")
    assert run(repo, "--path", "code.py") == 0
    assert head_file(repo, "code.py") == "GOOD = 1\n"


def test_a_record_without_a_final_newline(repo: Path) -> None:
    """A hunk at the end of a file without a final newline applies exactly."""

    (repo / "CHANGELOG.md").write_text("# Changelog", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "no newline")
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n- Ours.", encoding="utf-8")

    assert run(repo, "--hunks", "CHANGELOG.md=Ours.") == 0

    assert head_file(repo, "CHANGELOG.md") == "# Changelog\n\n- Ours."


def test_apply_hunks_checks_the_removed_lines() -> None:
    """A hunk whose removed lines differ from the base raises instead of guessing."""

    hunk = shared_commit.Hunk(old_start=1, old_count=1, removed=("x\n",), added=("y\n",))

    with pytest.raises(shared_commit.RequestError):
        shared_commit.apply_hunks("z\n", [hunk])


def test_refuses_a_hunk_that_joins_another_paragraph() -> None:
    """Our added line beside a removed paragraph of another session stops the commit.

    On December 30 one added TODO line took 154 removed lines of done items into our commit.
    """

    hunk = shared_commit.Hunk(
        old_start=2,
        old_count=4,
        removed=("\n", "- [x] Their done item.\n", "\n", "- [x] Another done item.\n"),
        added=("  - [x] Our subitem.\n",),
    )

    with pytest.raises(shared_commit.RequestError, match="another paragraph"):
        shared_commit.select_hunks([hunk], ["Our subitem."])
    assert shared_commit.select_hunks([hunk], ["Our subitem.", "Their done item."])[0] == [
        hunk
    ]


@pytest.mark.parametrize(
    ("removed", "added"),
    [
        (
            ("- Old wording of our item.\n",),
            ("- A new wording of our item,\n", "  in two lines.\n"),
        ),
        (("- One.\n", "\n", "- Two.\n"), ("- One, new.\n", "\n", "- Two, new.\n")),
        ((), ("- Our new entry.\n", "\n")),
        (("<!-- working-on: X -->\n", "\n", "- [/] Our item.\n"), ("- [x] Our new item.\n",)),
    ],
)
def test_takes_a_rewrite_of_our_own_paragraphs(
    removed: tuple[str, ...], added: tuple[str, ...]
) -> None:
    """A rewrite, an insertion, or a closed item with its marker is ours as a whole."""

    hunk = shared_commit.Hunk(
        old_start=1, old_count=len(removed), removed=removed, added=added
    )

    assert shared_commit.select_hunks([hunk], ["new"])[0] == [hunk]
