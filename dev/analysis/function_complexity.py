"""Rank first-party Python functions by source length and maximum block nesting.

Usage:
    python dev/analysis/function_complexity.py [--limit 25] [--include-tests]
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path
import subprocess

SKIPPED_PARTS = {"_vendor", "metadata", "reference", "tmp", ".venv"}
NESTING_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)


def depth(node: ast.AST, current: int = 0) -> int:
    """Return the deepest indentation nesting inside one function body.

    An ``elif`` is one more `ast.If` in the parent's ``orelse``, but it costs the reader no
    indentation, so a chain of them stays at its parent's level.
    """

    best = current
    elif_chain = (
        isinstance(node, ast.If)
        and len(node.orelse) == 1
        and isinstance(node.orelse[0], ast.If)
    )
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        nested = isinstance(child, NESTING_NODES) and not (
            elif_chain and isinstance(node, ast.If) and child is node.orelse[0]
        )
        best = max(best, depth(child, current + 1 if nested else current))
    return best


def tracked_paths(root: Path) -> list[Path]:
    """Return tracked first-party Python files."""

    output = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout
    paths = []
    for raw in output.split(b"\0"):
        if not raw:
            continue
        relative = Path(raw.decode())
        if any(part in SKIPPED_PARTS for part in relative.parts):
            continue
        paths.append(relative)
    return paths


def main() -> int:
    """Print the longest and deepest first-party functions."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--include-tests", action="store_true")
    args = parser.parse_args()

    root = Path.cwd()
    rows = []
    for relative in tracked_paths(root):
        if not args.include_tests and relative.parts[0] == "tests":
            continue
        try:
            tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            rows.append(
                (
                    (node.end_lineno or node.lineno) - start + 1,
                    depth(node),
                    relative,
                    node.name,
                    start,
                )
            )

    print("== longest ==")
    for length, nesting, path, name, line in sorted(rows, reverse=True)[: args.limit]:
        print(f"{length:5d} lines  depth {nesting}  {path}:{line}:{name}")
    print("\n== deepest ==")
    deepest = sorted(rows, key=lambda row: (row[1], row[0]), reverse=True)[: args.limit]
    for length, nesting, path, name, line in deepest:
        print(f"depth {nesting}  {length:5d} lines  {path}:{line}:{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
