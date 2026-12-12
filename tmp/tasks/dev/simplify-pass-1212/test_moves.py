"""Propose mirrored test paths from an owner table.

Usage: test_moves.py OWNERS.tsv DOMAIN OVERRIDES.txt > moves.txt

OWNERS.tsv comes from ``test_owner.py``. OVERRIDES lines hold ``test_name owner_dir
[new_name]`` for tests whose best folder is wrong. A folder is cut at its first ``k8s`` part
or non-identifier part, so a manifest test goes to the folder that owns the manifest.
Collisions go to standard error.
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


# Manifest folders and web-app source trees end a mirrored path.
CUT_PARTS = {"k8s", "src", "public"}


def mirror_parts(owner):
    """Return the folder parts of the package that a test of ``owner`` mirrors."""
    parts = Path(owner).parts
    keep = [parts[0]]
    for part in parts[1:]:
        if part in CUT_PARTS or not part.isidentifier():
            break
        keep.append(part)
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
        srcs = [p.stem for p in Path(owner).glob("*.py")] if owner != domain else []
        # A test that leaves its domain keeps the domain prefix when the target's modules
        # carry it, as ``splat_*`` modules in ``ingestion/workflows`` do.
        keeps_domain = parts[0] != domain and any(s.startswith(domain + "_") for s in srcs)
        for prefix in (f"test_map_{domain}_", f"test_{domain}_"):
            if stem.startswith(prefix) and not keeps_domain:
                stem = "test_" + stem[len(prefix) :]
                break
        last = parts[-1]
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
