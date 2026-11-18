"""Exercise prose rename selection and scoring through real Git repositories."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import ModuleType

import pytest


CHECKER = Path(__file__).resolve().parents[2] / "dev/_vendor/asd_ste100/check-prose.py"
LEGACY_PROSE = "Furthermore, we leverage robust capabilities to facilitate outcomes.\n"


@pytest.fixture
def checker(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load the script with its sibling linter and dataclass module identity."""
    spec = importlib.util.spec_from_file_location("prose_rename_checker", CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a committed prose base without using the caller's index."""
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Prose fixture")
    return tmp_path


def git(*args: str) -> bytes:
    """Run one fixture Git command and retain its exact output."""
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def move_documents(repository: Path, count: int) -> list[tuple[str, str]]:
    """Commit documents, then move them without staging the moves."""
    mappings = [(f"old-{number}.md", f"new-{number}.md") for number in range(count)]
    for old, _new in mappings:
        (repository / old).write_text(LEGACY_PROSE, encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "Base prose")
    for old, new in mappings:
        (repository / old).rename(repository / new)
    return mappings


def test_explicit_bulk_renames_skip_pairwise_inference_and_keep_scores(
    checker: ModuleType,
    repository: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A 62-document move uses every explicit base without pairwise comparisons."""
    mappings = move_documents(repository, 62)
    index_before = (repository / ".git/index").read_bytes()

    def unexpected_comparison(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Explicit mappings entered automatic pairwise inference")

    monkeypatch.setattr(checker.difflib, "SequenceMatcher", unexpected_comparison)
    args = ["--json", "--fail-over", "0"]
    for old, new in mappings:
        args.extend(["--rename", f"{old}={new}"])
    assert checker.main(args) == 0
    results = json.loads(capsys.readouterr().out)
    expected_score = checker.STE_LINT.lint(LEGACY_PROSE, False)["total_per100w"]
    assert expected_score > 2.5
    assert [result["path"] for result in results] == sorted(new for _old, new in mappings)
    for result in results:
        assert result["change"] == "renamed"
        assert result["score"] == result["base_score"] == expected_score
        assert result["passed"] is True
        assert result["reason"] == "legacy score did not regress"
    assert (repository / ".git/index").read_bytes() == index_before


def test_ordinary_unstaged_rename_keeps_baseline_and_index(
    checker: ModuleType,
    repository: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without explicit mappings, an unstaged move still receives its old score."""
    move_documents(repository, 1)
    index_before = (repository / ".git/index").read_bytes()
    assert checker.main(["--json", "--fail-over", "0"]) == 0
    result = json.loads(capsys.readouterr().out)[0]
    assert result["path"] == "new-0.md"
    assert result["change"] == "renamed"
    assert result["score"] == result["base_score"] > 2.5
    assert result["reason"] == "legacy score did not regress"
    assert (repository / ".git/index").read_bytes() == index_before


@pytest.mark.parametrize("explicit", [False, True])
def test_rename_rejects_prose_regression(
    checker: ModuleType,
    repository: Path,
    capsys: pytest.CaptureFixture[str],
    explicit: bool,
) -> None:
    """Both selection routes reject a changed file whose score exceeds its base."""
    move_documents(repository, 1)
    (repository / "new-0.md").write_text(LEGACY_PROSE + "Leverage leverage.\n")
    args = ["--json", "--fail-over", "0"]
    if explicit:
        args.extend(["--rename", "old-0.md=new-0.md"])
    assert checker.main(args) == 1
    result = json.loads(capsys.readouterr().out)[0]
    assert result["change"] == "renamed"
    assert result["score"] > result["base_score"]
    assert result["reason"] == "prose score regressed"


def test_explicit_mapping_keeps_unmapped_new_prose_subject_to_threshold(
    checker: ModuleType,
    repository: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An explicit map does not grant a baseline to unrelated new prose."""
    move_documents(repository, 1)
    (repository / "unrelated.md").write_text(LEGACY_PROSE)
    assert checker.main(["--json", "--rename", "old-0.md=new-0.md"]) == 1
    results = json.loads(capsys.readouterr().out)
    assert results[0]["passed"] is True
    assert results[1]["base_score"] is None
    assert results[1]["reason"] == "new prose exceeds threshold"


def test_staged_rename_remains_native_git_discovery(
    checker: ModuleType,
    repository: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A staged move keeps Git's rename origin without an explicit mapping."""
    move_documents(repository, 1)
    git("add", "-A")
    assert checker.main(["--json", "--fail-over", "0"]) == 0
    result = json.loads(capsys.readouterr().out)[0]
    assert result["change"] == "renamed"
    assert result["score"] == result["base_score"]
