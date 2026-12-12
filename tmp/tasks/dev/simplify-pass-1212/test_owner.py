"""Map each flat test file to the source package it mostly exercises.

Usage: test_owner.py DOMAIN [TESTDIR]
Counts imported names (AST), dotted strings, and repository paths in strings.
"""

import ast
import re
import sys
from collections import Counter
from pathlib import Path

domain = sys.argv[1]
testdir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("tests", domain)
mods = {}
for p in Path(domain).rglob("*.py"):
    if "__pycache__" in p.parts:
        continue
    mods[".".join(p.with_suffix("").parts)] = p
dirs = {
    str(p.parent)
    for p in Path(domain).rglob("*")
    if p.is_file() and "__pycache__" not in p.parts
}
dotted = re.compile(r"\b(" + re.escape(domain) + r"(?:\.[A-Za-z_][A-Za-z0-9_]*)+)")
pathre = re.compile(r"\b(" + re.escape(domain) + r"(?:/[A-Za-z0-9_.\-]+)+)")


def resolve(name):
    parts = name.split(".")
    for i in range(len(parts), 1, -1):
        cand = ".".join(parts[:i])
        if cand in mods:
            return str(mods[cand].parent), cand
    return None, None


for t in sorted(testdir.glob("test_*.py")):
    text = t.read_text()
    pk = Counter()
    md = Counter()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    seen_import_spans = []
    if tree:
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.ImportFrom)
                and n.level == 0
                and n.module
                and n.module.split(".")[0] == domain
            ):
                for a in n.names:
                    full = f"{n.module}.{a.name}"
                    d, m = resolve(full) if full in mods else resolve(n.module)
                    if d:
                        pk[d] += 2
                        md[m] += 2
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if a.name.split(".")[0] == domain:
                        d, m = resolve(a.name)
                        if d:
                            pk[d] += 2
                            md[m] += 2
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                for s in dotted.findall(n.value):
                    d, m = resolve(s)
                    if d:
                        pk[d] += 1
                        md[m] += 1
                for s in pathre.findall(n.value):
                    p = Path(s)
                    while str(p) not in dirs and len(p.parts) > 1:
                        p = p.parent
                    if str(p) in dirs:
                        pk[str(p)] += 1
    top = pk.most_common(3)
    best = top[0][0] if top else "-"
    share = top[0][1] / sum(pk.values()) if top else 0
    mod = md.most_common(1)[0][0] if md else "-"
    print(f"{t.name}\t{best}\t{share:.2f}\t{mod}\t{top[1:]}")
