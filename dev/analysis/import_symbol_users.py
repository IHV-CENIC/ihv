"""List first-party tracked Python files importing one symbol from one module.

The file set is ``tracked_python_paths`` with tests, so archived copies and lint-excluded files
are left out.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dev.tools.python_sources import tracked_python_paths  # noqa: E402


def main() -> int:
    """Print exact import sites for a requested module symbol."""
    parser = argparse.ArgumentParser()
    parser.add_argument("module")
    parser.add_argument("symbol")
    args = parser.parse_args()

    for path in tracked_python_paths(ROOT, include_tests=True):
        raw_path = str(path.relative_to(ROOT))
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
