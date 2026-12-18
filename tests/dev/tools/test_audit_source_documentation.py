"""Check the source documentation audit against a real temporary Git repository."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dev.tools import audit_source_documentation as audit
from tests.support.git_repository_support import GitRepository


def test_audit_uses_the_collection_rule_and_lint_inventory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    git_repository: GitRepository,
) -> None:
    """Report collected tests and helpers, and skip files marked ihv-lint-exclude."""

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
    git_repository(tmp_path, files)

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
