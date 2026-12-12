"""Compare Python logic or shell headers across two source files."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Filename entrypoints need the repository root before importing shared dev modules.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dev.tools.python_source_facts import normalized_python


def shell_body(source: str) -> str:
    """Remove the leading shell comment block and preserve the complete body."""
    lines = source.splitlines(keepends=True)
    interpreters = []
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("#")):
        line = lines.pop(0)
        if line.startswith("#!"):
            interpreters.append(line)
    return "".join(interpreters + lines)


def main() -> int:
    """Compare two local source snapshots and fail when executable content differs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--kind", choices=("python", "shell-header"), default="python")
    args = parser.parse_args()
    normalize = normalized_python if args.kind == "python" else shell_body
    equal = normalize(args.before.read_text()) == normalize(args.after.read_text())
    print("Source preserved" if equal else "Executable source differs")
    return 0 if equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
