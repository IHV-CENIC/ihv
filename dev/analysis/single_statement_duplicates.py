"""Report exact nontrivial one-statement Python function bodies across production sources."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dev.python_maintainability import FunctionRecord, _parse_module  # noqa: E402


SKIPPED_PARTS = {"_vendor", "metadata", "reference", "tests", "tmp"}
MIN_TOKENS = 8


def tracked_python_paths(root: Path) -> list[Path]:
    """Return tracked production Python paths under the repository root."""

    output = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout
    return [
        root / relative
        for raw in output.split(b"\0")
        if raw
        for relative in [Path(raw.decode())]
        if not any(part in SKIPPED_PARTS for part in relative.parts)
    ]


def main() -> None:
    """Print cross-file exact one-statement duplicate groups in stable order."""

    root = ROOT
    groups: dict[str, list[FunctionRecord]] = defaultdict(list)
    for path in tracked_python_paths(root):
        for function in _parse_module(root, path).functions:
            if function.statement_count == 1 and len(function.body_tokens) >= MIN_TOKENS:
                groups[function.body_key].append(function)
    duplicates = [
        sorted(group, key=lambda item: (str(item.path), item.line, item.name))
        for group in groups.values()
        if len({item.path for item in group}) > 1
    ]
    duplicates.sort(key=lambda group: (-len(group), str(group[0].path), group[0].line))
    print(f"single_statement_duplicate_groups={len(duplicates)}")
    for group in duplicates:
        print("DUPLICATE")
        for function in group:
            print(f"  {function.path}:{function.line}:{function.name}")


if __name__ == "__main__":
    main()
