"""Propose mirrored test paths from an owner table.

Usage: test_moves.py OWNERS.tsv DOMAIN OVERRIDES.txt > moves.txt

OWNERS.tsv comes from ``test_owner.py``. OVERRIDES lines hold ``test_name owner_dir
[new_name]`` for tests whose best folder is wrong. A folder is cut at its first ``k8s`` part
or non-identifier part, then moved up until it holds a Python file, so manifest and shell
tests go to the package that owns them. Collisions go to standard error.
"""

import sys
from collections import defaultdict
from pathlib import Path

owners_path, domain, overrides_path = sys.argv[1:4]
over = {}
for line in Path(overrides_path).read_text().splitlines():
    if line.strip() and not line.startswith("#"):
        parts = line.split()
        over[parts[0]] = parts[1:]


def mirror_parts(owner):
    """Return the folder parts of the package that a test of ``owner`` mirrors."""
    parts = Path(owner).parts
    keep = [parts[0]]
    for part in parts[1:]:
        if part == "k8s" or not part.isidentifier():
            break
        keep.append(part)
    while len(keep) > 1 and not any(Path(*keep).glob("*.py")):
        keep.pop()
    return tuple(keep)


moves = []
for line in Path(owners_path).read_text().splitlines():
    name, owner, *_ = line.split("\t")
    new_name = None
    if name in over:
        owner = over[name][0]
        new_name = over[name][1] if len(over[name]) > 1 else None
    parts = mirror_parts(owner) if owner != "-" else (domain,)
    owner = "/".join(parts)
    if new_name is None:
        stem = name
        for prefix in (f"test_map_{domain}_", f"test_{domain}_"):
            if stem.startswith(prefix):
                stem = "test_" + stem[len(prefix) :]
        last = parts[-1]
        srcs = [p.stem for p in Path(owner).glob("*.py")] if owner != domain else []
        if len(parts) > 1 and stem.startswith(f"test_{last}_"):
            share = sum(s.startswith(last + "_") for s in srcs) / max(len(srcs), 1)
            if share < 0.5:
                stem = "test_" + stem[len(f"test_{last}_") :]
        new_name = stem
    old = f"tests/{domain}/{name}"
    new = f"tests/{owner}/{new_name}"
    if old != new:
        moves.append((old, new))
seen = defaultdict(list)
for old, new in moves:
    seen[new].append(old)
for new, olds in seen.items():
    if len(olds) > 1 or Path(new).exists():
        print(f"# COLLISION {new} <- {olds}", file=sys.stderr)
for old, new in sorted(moves, key=lambda m: m[1]):
    print(old, new)
