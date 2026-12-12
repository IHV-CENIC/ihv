"""Recheck tracked source size and documentation coverage for the TODO audit.

Run ``python -m dev.tools.audit_source_documentation --root CHECKOUT``. The audit reads tracked
Python and shell files through ``tracked_source_paths``, so it skips files marked
``ihv-lint-exclude`` and vendor, metadata, reference, and scratch folders. In test files,
undocumented tests come from ``collected_tests``, which
``tests/dev/tools/test_suite_contracts.py`` also uses.
"""

from typing import TypedDict
import argparse
import ast
import json
from pathlib import Path

from dev.tools.python_source_facts import collected_tests
from dev.tools.python_sources import tracked_source_paths


class CoverageReport(TypedDict):
    """Hold source inventory counts and findings."""

    large_production: list[list[str | int]]
    large_tests: list[list[str | int]]
    thin_shell_headers: list[str]
    undocumented_tests: list[list[str | int]]
    undocumented_module_helpers: list[list[str | int]]
    undocumented_definitions: int


def _undocumented(
    path: Path, nodes: list[ast.FunctionDef | ast.AsyncFunctionDef]
) -> list[list[str | int]]:
    """Return path, name, first line, and line count for each node without a docstring."""
    entries: list[list[str | int]] = []
    for node in nodes:
        if ast.get_docstring(node):
            continue
        assert node.end_lineno is not None
        entries.append([str(path), node.name, node.lineno, node.end_lineno - node.lineno + 1])
    return entries


def main(argv: list[str] | None = None) -> int:
    """Report source lengths and missing documentation in a selected Git checkout."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--max-lines", type=int, default=500)
    parser.add_argument("--shell-min-lines", type=int, default=40)
    parser.add_argument("--shell-min-comments", type=int, default=4)
    args = parser.parse_args(argv)
    if min(args.max_lines, args.shell_min_lines, args.shell_min_comments) < 1:
        parser.error("Thresholds must be positive")
    paths = [
        path.relative_to(args.root)
        for pathspec in ("*.py", "*.sh")
        for path in tracked_source_paths(args.root, pathspec, include_tests=True)
    ]
    result: CoverageReport = {
        "large_production": [],
        "large_tests": [],
        "thin_shell_headers": [],
        "undocumented_tests": [],
        "undocumented_module_helpers": [],
        "undocumented_definitions": 0,
    }
    for path in paths:
        source = (args.root / path).read_text()
        lines = source.splitlines()
        if path.suffix == ".sh":
            if (
                len(lines) > args.shell_min_lines
                and sum(line.lstrip().startswith("#") for line in lines)
                < args.shell_min_comments
            ):
                result["thin_shell_headers"].append(str(path))
            continue
        tree = ast.parse(source)
        is_test = path.parts[0] == "tests" or path.name.startswith("test_")
        if len(lines) > args.max_lines:
            result["large_tests" if is_test else "large_production"].append(
                [str(path), len(lines)]
            )
        for node in ast.walk(tree):
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and not ast.get_docstring(node):
                result["undocumented_definitions"] += 1
        tests = collected_tests(tree) if is_test else []
        helpers = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node not in tests
        ]
        result["undocumented_tests"].extend(_undocumented(path, tests))
        result["undocumented_module_helpers"].extend(_undocumented(path, helpers))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
