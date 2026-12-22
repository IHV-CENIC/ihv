"""List the live objects in kubectl diff files whose changed lines include hostname list items.

Usage: python objects_by_kind.py DIFF_DIR
Prints one line per object: kind, namespace/name, diff file, and whether the object diff
has other changed lines.
"""

import re
import sys
from pathlib import Path

HOST = re.compile(r"^[+-]\s+- [a-z0-9][a-z0-9.-]*$")
CSV = re.compile(r"^[+-].*(value: |_AVOID_NODES=)[a-z0-9.-]+(,[a-z0-9.-]+)+$")
IGNORED = re.compile(r"^[+-]\s+generation: \d+$")
HEADER = re.compile(r"^\+\+\+ \S+/MERGED-\d+/(\S+)")

for path in sorted(Path(sys.argv[1]).glob("*.diff")):
    current = None
    objects: dict[str, list[int]] = {}
    for line in path.read_text().splitlines():
        match = HEADER.match(line)
        if match:
            current = match.group(1)
            objects[current] = [0, 0]
            continue
        if current is None or line.startswith(("+++", "---", "diff ")):
            continue
        if not line.startswith(("+", "-")):
            continue
        if HOST.match(line) or CSV.match(line):
            objects[current][0] += 1
        elif not IGNORED.match(line):
            objects[current][1] += 1
    for name, (lists, other) in objects.items():
        group, _, rest = name.partition(".")
        parts = name.split(".")
        kind, namespace, obj = parts[-3], parts[-2], parts[-1]
        print(f"{kind}\t{namespace}/{obj}\tlists={lists}\tother={other}\t{path.name}")
