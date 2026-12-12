"""Rank, for each flat test file, the source folders it exercises.

Usage: python tmp/tasks/dev/simplify-pass-1212/test_owner.py DOMAIN [TESTDIR]

The script counts imported names (weight 2), dotted module names in strings, and repository
paths in strings (weight 1) across every project domain, so a test that exercises another
domain's code points there. It prints one tab-separated row for each ``test_*.py`` file in
TESTDIR (default ``tests/DOMAIN``): file name, best folder, that folder's share of the
weight, best module, and the next two folders.
"""

import ast
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

DOMAINS = (
    "GIS common dev ingestion k8s map metadata notebooks sage security sensors splat "
    "storage yolo"
).split()
domain = sys.argv[1]
testdir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("tests", domain)
tracked = subprocess.run(
    ["git", "ls-files", "--", *DOMAINS], capture_output=True, text=True, check=True
).stdout.split()
mods = {".".join(Path(p).with_suffix("").parts): Path(p) for p in tracked if p.endswith(".py")}
dirs = {str(Path(p).parent) for p in tracked}
alternation = "|".join(DOMAINS)
dotted = re.compile(rf"\b((?:{alternation})(?:\.[A-Za-z_][A-Za-z0-9_]*)+)")
pathre = re.compile(rf"\b((?:{alternation})(?:/[A-Za-z0-9_.\-{{}}]+)+)")


def resolve(name):
    """Return the folder and module of the longest module prefix of a dotted name."""
    parts = name.split(".")
    for i in range(len(parts), 1, -1):
        candidate = ".".join(parts[:i])
        if candidate in mods:
            return str(mods[candidate].parent), candidate
    return None, None


for test in sorted(testdir.glob("test_*.py")):
    text = test.read_text()
    folders = Counter()
    modules = Counter()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    for node in ast.walk(tree) if tree else ():
        names = []
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                full = f"{node.module}.{alias.name}"
                names.append(full if full in mods else node.module)
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            for name in dotted.findall(node.value):
                folder, module = resolve(name)
                if folder:
                    folders[folder] += 1
                    modules[module] += 1
            for raw in pathre.findall(node.value):
                path = Path(raw)
                while str(path) not in dirs and len(path.parts) > 1:
                    path = path.parent
                if str(path) in dirs:
                    folders[str(path)] += 1
        for name in names:
            if name.split(".")[0] in DOMAINS:
                folder, module = resolve(name)
                if folder:
                    folders[folder] += 2
                    modules[module] += 2
    top = folders.most_common(3)
    best = top[0][0] if top else "-"
    share = top[0][1] / sum(folders.values()) if top else 0
    module = modules.most_common(1)[0][0] if modules else "-"
    print(f"{test.name}\t{best}\t{share:.2f}\t{module}\t{top[1:]}")
