"""List tracked Python files importing one symbol from one module."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path
import subprocess


def main() -> int:
    """Print exact import sites for a requested module symbol."""
    parser = argparse.ArgumentParser()
    parser.add_argument("module")
    parser.add_argument("symbol")
    args = parser.parse_args()

    paths = subprocess.run(
        ["git", "ls-files", "*.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    for raw_path in paths:
        path = Path(raw_path)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=raw_path)
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != args.module:
                continue
            for alias in node.names:
                if alias.name == args.symbol:
                    imported_as = alias.asname or alias.name
                    print(f"{raw_path}:{node.lineno}:{imported_as}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
