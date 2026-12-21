"""Preserve analysis facts, lexical scope, path rules and strict versus collected errors."""

import ast
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from dev.tools import python_maintainability as maintainability
from dev.analysis import forwarding_families as families
from dev.tools.python_source_facts import (
    collected_tests,
    from_import_module,
    imported_names,
    module_name,
    normalized_python,
    package_parts,
    parse_module,
    parse_modules,
    renamed_tokens,
)


SOURCE = '''import external.worker
from package.worker import run
from . import relative

def top():
    """Ignore this leading description."""
    return worker.target(1)

class Thing:
    def method(self):
        emit()

    async def async_method(self):
        return runner()

    def nested(self):
        def inner():
            return child()
        return inner()

    class Inner:
        def hidden(self):
            return hidden()

async def async_top():
    return go()

async def awaiting():
    return await send()

if True:
    def conditional():
        return conditional_call()
'''


@pytest.fixture
def source_repo(tmp_path, monkeypatch, git_repository):
    """Keep all source and Git index changes inside an isolated repository."""
    root = git_repository(tmp_path / "repo", {"app.py": SOURCE})
    path = root / "app.py"
    monkeypatch.setattr(families, "ROOT", root)
    return root, path


def test_full_facts_keep_body_fields_nested_functions_and_imports(source_repo):
    """Keep exact model fields, nested definitions, and resolved import names."""
    root, path = source_repo
    module = parse_module(root, path)
    assert module.path == Path("app.py")
    assert module.module_name == "app"
    assert module.definition_count == 4
    assert module.imports == frozenset(
        {"external.worker", "package.worker", "package.worker.run"}
    )
    records = {record.name: record for record in module.functions}
    assert set(records) == {
        "top",
        "method",
        "async_method",
        "nested",
        "inner",
        "hidden",
        "async_top",
        "awaiting",
        "conditional",
    }
    assert {name for name, record in records.items() if record.is_forwarder} == {
        "top",
        "method",
        "async_method",
        "inner",
        "hidden",
        "async_top",
        "conditional",
    }
    top = records["top"]
    assert isinstance(top, maintainability.FunctionRecord)
    assert set(asdict(top)) == {
        "path",
        "name",
        "line",
        "end_line",
        "body_key",
        "body_source",
        "body_tokens",
        "statement_count",
        "is_forwarder",
    }
    assert top.line == 5
    assert top.end_line == 7
    nested, inner = records["nested"], records["inner"]
    assert nested.line < inner.line <= inner.end_line < nested.end_line
    assert top.body_source == "return worker.target(1)"
    assert top.statement_count == 1
    assert top.body_tokens == ("return", "worker", ".", "target", "(", "1", ")")
    assert len(renamed_tokens(top.body_source)) == len(top.body_tokens)
    assert records["nested"].statement_count == 2
    assert records["awaiting"].is_forwarder is False


def test_renamed_tokens_number_names_and_keep_keywords_builtins_and_attributes():
    """Two bodies that differ only in their names give one token list."""

    first = renamed_tokens(
        "total = len(rows)\nfor row in rows:\n    total += row.size\nreturn total"
    )
    second = renamed_tokens(
        "count = len(items)\nfor item in items:\n    count += item.size\nreturn count"
    )

    assert first == second
    assert first[:6] == ("v0", "=", "len", "(", "v1", ")")
    assert first[6:9] == ("for", "v2", "in")
    assert first[13:16] == ("v2", ".", "size")
    assert renamed_tokens("return row.size") != renamed_tokens("return row.count")
    assert renamed_tokens('return f"{row!r}"')[3:6] == ("v0", "!", "r")


def test_direct_forwarders_keep_lexical_owner_scope_and_targets(source_repo):
    """The family command omits nested and conditional functions while retaining methods."""
    _, _path = source_repo
    records = families.forwarders()
    assert [(r.owner, r.name, r.target) for r in records] == [
        ("<module>", "top", "worker.target"),
        ("Thing", "method", "emit"),
        ("Thing", "async_method", "runner"),
        ("<module>", "async_top", "go"),
    ]
    assert all(record.path == Path("app.py") for record in records)
    assert records[0].line == 5


def test_parser_collects_distinct_bad_paths_but_direct_calls_raise(source_repo):
    """Keep missing, invalid syntax and undecodable source visible without changing policy."""
    root, path = source_repo
    invalid = root / "invalid.py"
    invalid.write_text("def broken(:\n")
    undecodable = root / "undecodable.py"
    undecodable.write_bytes(b"\xff")
    missing = root / "missing.py"
    modules, failures = parse_modules(root, [path, invalid, path, missing, undecodable])
    assert len(modules) == 1
    assert {item[0] for item in failures} == {
        Path("invalid.py"),
        Path("missing.py"),
        Path("undecodable.py"),
    }
    with pytest.raises(SyntaxError):
        parse_module(root, invalid)
    with pytest.raises(FileNotFoundError):
        parse_module(root, missing)
    subprocess.run(["git", "-C", str(root), "add", "invalid.py"], check=True)
    with pytest.raises(SyntaxError):
        families.forwarders()


def test_direct_forwarders_preserve_lexical_symlink_paths(source_repo, tmp_path):
    """A tracked alias keeps its repository path even when its target lies outside it."""
    root, _path = source_repo
    target = tmp_path / "outside.py"
    target.write_text("def alias_target():\n    return elsewhere()\n")
    alias = root / "alias.py"
    alias.symlink_to(target)
    subprocess.run(["git", "-C", str(root), "add", "alias.py"], check=True)
    records = families.forwarders()
    assert [(r.path, r.name) for r in records if r.name == "alias_target"] == [
        (Path("alias.py"), "alias_target")
    ]
    with pytest.raises(ValueError):
        parse_module(root, alias)


def test_imported_names_resolve_relative_imports_and_submodule_candidates() -> None:
    """Resolve each relative import against the package and keep each imported name."""
    tree = ast.parse(
        "import a.b\nfrom . import c\nfrom ..d import e\nfrom f import g\n"
        "def lazy():\n    from .h import i\n"
        "from ...too_far import j\nfrom .k import *\n"
    )
    assert imported_names(ast.walk(tree), ("pkg", "sub")) == {
        "a.b",
        "pkg.sub",
        "pkg.sub.c",
        "pkg.d",
        "pkg.d.e",
        "f",
        "f.g",
        "pkg.sub.h",
        "pkg.sub.h.i",
        "pkg.sub.k",
    }
    assert imported_names(tree.body[:1], ("pkg",)) == {"a.b"}


def test_module_and_package_names_come_from_the_repository_path() -> None:
    """Name a module and its package from its path, without the ``mcp/src`` root."""

    assert module_name(Path("pkg/sub/mod.py")) == "pkg.sub.mod"
    assert module_name(Path("pkg/sub/__init__.py")) == "pkg.sub"
    assert module_name(Path("mcp/src/server/app.py")) == "server.app"
    assert package_parts(Path("pkg/sub/mod.py")) == ["pkg", "sub"]
    assert package_parts(Path("pkg/sub/__init__.py")) == ["pkg", "sub"]


def test_from_import_module_resolves_relative_levels() -> None:
    """Give the absolute module of each ``from`` import, and ``None`` above the top package."""

    def module(source: str) -> str | None:
        node = ast.parse(source).body[0]
        assert isinstance(node, ast.ImportFrom)
        return from_import_module(node, ["pkg", "sub"])

    assert module("from os import path") == "os"
    assert module("from . import mod") == "pkg.sub"
    assert module("from .tools import run") == "pkg.sub.tools"
    assert module("from .. import base") == "pkg"
    assert module("from ...outside import name") is None


def test_collected_tests_ignore_helpers_and_non_test_classes() -> None:
    """Count top-level tests and ``Test`` class methods, not helpers or other classes."""

    tree = ast.parse(
        "def test_a(): pass\n"
        "def helper(): pass\n"
        "class TestB:\n    def test_b(self): pass\n    def setup_method(self): pass\n"
        "class Builder:\n    def test_c(self): pass\n"
        "def outer():\n    def test_d(): pass\n"
    )

    assert [node.name for node in collected_tests(tree)] == ["test_a", "test_b"]


def test_normalized_python_ignores_docstrings_but_not_logic() -> None:
    """Ignore documentation changes without ignoring an executable return value."""
    before = 'async def load():\n    """Old docs."""\n    return 1\n'
    after = 'async def load():\n    """New docs."""\n    return 1\n'
    assert normalized_python(before) == normalized_python(after)
    assert normalized_python(before) != normalized_python(
        after.replace("return 1", "return 2")
    )


def test_normalized_python_keeps_type_comments() -> None:
    """Type checkers read type comments, so a changed one is an executable change."""
    assert normalized_python("x = []  # type: list[int]\n") != normalized_python(
        "x = []  # type: list[str]\n"
    )
