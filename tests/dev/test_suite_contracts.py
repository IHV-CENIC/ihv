"""Enforce the docstring rule that tests/README.md sets for every collected test."""

import ast
from pathlib import Path

from dev.tools.python_sources import tracked_python_paths

ROOT = Path(__file__).resolve().parents[2]


def _collected_tests(tree: ast.Module) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return the test functions and ``Test`` class methods that pytest collects by default."""

    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    tests = [node for node in tree.body if isinstance(node, functions)]
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            tests.extend(item for item in node.body if isinstance(item, functions))
    return [node for node in tests if node.name.startswith("test")]


def test_collected_tests_ignore_helpers_and_non_test_classes() -> None:
    """Count top-level tests and ``Test`` class methods, not helpers or other classes."""

    tree = ast.parse(
        "def test_a(): pass\n"
        "def helper(): pass\n"
        "class TestB:\n    def test_b(self): pass\n    def setup_method(self): pass\n"
        "class Builder:\n    def test_c(self): pass\n"
        "def outer():\n    def test_d(): pass\n"
    )

    assert [node.name for node in _collected_tests(tree)] == ["test_a", "test_b"]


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
        tests = _collected_tests(ast.parse(path.read_text(encoding="utf-8")))
        checked += len(tests)
        missing.extend(
            f"{relative}:{node.lineno} {node.name}"
            for node in tests
            if not ast.get_docstring(node)
        )

    assert checked
    assert missing == []
