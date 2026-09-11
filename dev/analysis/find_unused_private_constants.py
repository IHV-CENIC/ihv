"""Identify private module constants with no Python name reads for review."""

import ast
import re
import subprocess
from pathlib import Path

paths = subprocess.check_output(["git", "ls-files", "*.py"], text=True).splitlines()
for name in paths:
    if name.startswith(("tests/", "reference/", "metadata/", "splat/_vendor/")):
        continue
    p = Path(name)
    if not p.is_file():
        continue
    tree = ast.parse(p.read_text())
    used = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        for target in targets:
            if (
                isinstance(target, ast.Name)
                and re.fullmatch(r"_[A-Z][A-Z_0-9]+", target.id)
                and target.id not in used
            ):
                print(f"{name}:{node.lineno}: {target.id}")
