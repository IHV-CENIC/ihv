"""Compare command blocks, inline identifiers, links, and numbers in Markdown."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re


PATTERNS = {
    "commands": re.compile(r"^(`{3,}|~{3,})[^\n]*\n.*?^\1[ \t]*$", re.MULTILINE | re.DOTALL),
    "identifiers": re.compile(r"`([^`\n]+)`"),
    "links": re.compile(r"\]\(([^)]+)\)|<(https?://[^>]+)>"),
    "numbers": re.compile(r"(?<![\w])\d+(?:[.,:]\d+)*(?:%|[A-Za-z]+)?"),
}


def changed_facts(before: str, after: str) -> list[str]:
    """Report changed token groups while preserving command-block order."""
    changed = []
    for name, pattern in PATTERNS.items():
        if name == "commands":
            left = [match.group(0) for match in pattern.finditer(before)]
            right = [match.group(0) for match in pattern.finditer(after)]
        else:
            left, right = pattern.findall(before), pattern.findall(after)
        equal = left == right if name == "commands" else Counter(left) == Counter(right)
        if not equal:
            changed.append(name)
    return changed


def main() -> int:
    """Compare two local Markdown files and report the changed token groups."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    changes = changed_facts(args.before.read_text(), args.after.read_text())
    print("Changed groups: " + ", ".join(changes) if changes else "Checked facts preserved")
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())
