"""Enforce the docstring rule that tests/README.md sets for every collected test."""

import ast
from pathlib import Path

from dev.tools.python_source_facts import collected_tests
from dev.tools.python_sources import tracked_python_paths

ROOT = Path(__file__).resolve().parents[2]


def test_every_collected_test_has_a_docstring() -> None:
    """Give every collected test a docstring, and find at least one test to check."""

    checked = 0
    missing = []
    for path in tracked_python_paths(ROOT, include_tests=True):
        relative = path.relative_to(ROOT)
        name = relative.name
        if relative.parts[0] != "tests" or not (
            name.startswith("test_") or name.endswith("_test.py")
        ):
            continue
        tests = collected_tests(ast.parse(path.read_text(encoding="utf-8")))
        checked += len(tests)
        missing.extend(
            f"{relative}:{node.lineno} {node.name}"
            for node in tests
            if not ast.get_docstring(node)
        )

    assert checked
    assert missing == []
