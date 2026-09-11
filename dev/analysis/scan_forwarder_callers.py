"""Rank forwarding wrappers by how many places actually call them.

`dev/audit_python_maintainability` lists forwarders but not their reach, so
a dead wrapper and a widely shared one look the same in its report. This counts
references per forwarder across tracked Python so unused and single-caller wrappers
surface first. Deleting one of those removes the function and its docstring, which
is the rare cleanup that reduces line count outright.

Run: `direnv exec . python dev/analysis/scan_forwarder_callers.py`
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dev.python_maintainability import _parse_modules  # noqa: E402

SKIP = {"_vendor", "metadata", "reference", "tmp"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-references", type=int, default=1)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout

    paths, sources = [], {}
    for raw in listed.split(b"\0"):
        if not raw:
            continue
        relative = Path(raw.decode())
        if any(part in SKIP for part in relative.parts):
            continue
        full = root / relative
        if not full.is_file():
            continue
        paths.append(full)
        sources[relative] = full.read_text(encoding="utf-8", errors="replace")

    modules, _ = _parse_modules(root, paths)
    forwarders = [
        record
        for module in modules
        for record in module.functions
        if record.is_forwarder and not record.name.startswith("__")
    ]
    print(f"forwarders={len(forwarders)}")

    rows = []
    for record in forwarders:
        pattern = re.compile(rf"\b{re.escape(record.name)}\b")
        references = 0
        for relative, source in sources.items():
            hits = len(pattern.findall(source))
            if relative == record.path:
                hits -= 1  # its own definition
            references += hits
        rows.append((references, record))

    rows.sort(key=lambda row: (row[0], str(row[1].path)))
    shown = [row for row in rows if row[0] <= args.max_references]
    print(f"forwarders_with_at_most_{args.max_references}_references={len(shown)}\n")
    for references, record in shown[: args.limit]:
        print(f"refs={references:2}  {record.path}:{record.line}:{record.name}")


if __name__ == "__main__":
    main()
