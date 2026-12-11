"""Check the source documentation audit against a real temporary Git repository."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from dev.tools import audit_source_documentation as audit


def test_audit_uses_the_collection_rule_and_lint_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report collected tests and helpers, and skip files marked ihv-lint-exclude."""

    for name in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    files = {
        "tests/test_app.py": (
            "def test_top():\n    pass\n"
            "def helper():\n    pass\n"
            "class TestGroup:\n    def test_method(self):\n        pass\n"
        ),
        "pkg/app.py": "def run():\n    pass\n",
        "pkg/upstream.py": "def skipped():\n    pass\n",
        ".gitattributes": "/pkg/upstream.py ihv-lint-exclude\n",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)

    assert audit.main(["--root", str(tmp_path)]) == 0
    report = json.loads(capsys.readouterr().out)

    assert report["undocumented_tests"] == [
        ["tests/test_app.py", "test_top", 1, 2],
        ["tests/test_app.py", "test_method", 6, 2],
    ]
    assert report["undocumented_module_helpers"] == [
        ["pkg/app.py", "run", 1, 2],
        ["tests/test_app.py", "helper", 3, 2],
    ]
    assert report["undocumented_definitions"] == 4
