"""Recheck tracked source size and documentation coverage for the TODO audit."""

from typing import TypedDict
import argparse
import ast
import json
from pathlib import Path
import subprocess


class CoverageReport(TypedDict):
    """Hold source inventory counts and findings."""

    large_production: list[list[str | int]]
    large_tests: list[list[str | int]]
    thin_shell_headers: list[str]
    undocumented_tests: list[list[str | int]]
    undocumented_module_helpers: list[list[str | int]]
    undocumented_definitions: int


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
        Path(path)
        for path in subprocess.check_output(
            ["git", "-C", str(args.root), "ls-files", "-z"], text=True
        ).split("\0")
        if path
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
        if (
            any(part in {"_vendor", "metadata", "reference", "tmp"} for part in path.parts)
            or not (args.root / path).is_file()
        ):
            continue
        if path.suffix not in {".py", ".sh"}:
            continue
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
        for node in tree.body:
            if not isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) or ast.get_docstring(node):
                continue
            assert node.end_lineno is not None
            entry: list[str | int] = [
                str(path),
                node.name,
                node.lineno,
                node.end_lineno - node.lineno + 1,
            ]
            result[
                "undocumented_tests"
                if node.name.startswith("test_")
                else "undocumented_module_helpers"
            ].append(entry)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
