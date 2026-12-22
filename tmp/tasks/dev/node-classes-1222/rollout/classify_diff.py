"""Sort the changed lines of each kubectl diff into hostname list items and other lines.

Usage: python classify_diff.py DIFF_DIR
Prints each diff file whose changed lines are not all hostname list items or the generation
counter, with those other lines.
"""

import re
import sys
from pathlib import Path

HOST = re.compile(r"^[+-]\s+- [a-z0-9][a-z0-9.-]*$")
IGNORED = re.compile(r"^[+-]\s+generation: \d+$")

clean = 0
for path in sorted(Path(sys.argv[1]).glob("*.diff")):
    other = []
    for line in path.read_text().splitlines():
        if line.startswith(("+++", "---")) or not line.startswith(("+", "-")):
            continue
        if HOST.match(line) or IGNORED.match(line):
            continue
        other.append(line)
    if other:
        print(f"== {path.name} ({len(other)} other lines)")
        for line in other[:12]:
            print("   ", line[:150])
    else:
        clean += 1
print(f"{clean} diffs change only hostname list items")
