"""Keep review snapshots tied to maintained source and historical evidence."""

import hashlib
from pathlib import Path
import runpy
import subprocess
from unittest.mock import Mock

import pytest


SOURCE_ROOT = (
    Path(__file__).resolve().parents[1] / "security/operations/credential_containment"
)
SOURCES = (
    "rotate-key.py",
    "rotate-password.py",
    "prepare-token-plan.py",
    "rotate-archive-tokens.py",
    "run-archive-rotation.py",
    "rotate-collector-tokens.py",
    "post-rotation-storage.py",
    "fixed-frame-storage.py",
)
EVIDENCE = (
    "rotation-result.json",
    "password-result.json",
    "collector-token-results.json",
    "archive-token-results.jsonl",
)


def test_review_snapshot_uses_maintained_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Read source as text without executing it; preserve snapshot bytes and digest."""

    monkeypatch.chdir(tmp_path)
    historical = tmp_path / "tmp/task-credential-containment"
    historical.mkdir(parents=True)
    (historical / "baseline-head.txt").write_text("baseline-commit\n")
    expected = "synthetic git diff\n"
    for filename in SOURCES:
        expected += (
            "\n\n--- Owned operational script: "
            + filename
            + " ---\n"
            + (SOURCE_ROOT / filename).read_text()
        )
    for index, filename in enumerate(EVIDENCE):
        content = f'{{"evidence": {index}}}\n'
        (historical / filename).write_text(content)
        expected += "\n\n--- Verification: " + filename + " ---\n" + content
    git_diff = Mock(return_value="synthetic git diff\n")
    monkeypatch.setattr(subprocess, "check_output", git_diff)

    runpy.run_path(str(SOURCE_ROOT / "prepare-review.py"), run_name="__main__")

    git_diff.assert_called_once_with(
        [
            "git",
            "diff",
            "--",
            "TODO.md",
            "CHANGELOG.md",
            "sensors/chirpstack/credential-transport-review-2026-09-09.md",
        ],
        text=True,
    )
    assert (historical / "review-snapshot.txt").read_text() == expected
    assert capsys.readouterr().out == (
        "Baseline baseline-commit\nSHA256 "
        + hashlib.sha256(expected.encode()).hexdigest()
        + "\n"
    )
    assert not list(historical.glob("*.py"))
