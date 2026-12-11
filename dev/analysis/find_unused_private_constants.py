"""Identify private module constants with no Python name reads for review."""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dev.tools.python_sources import tracked_python_paths  # noqa: E402

for p in tracked_python_paths(ROOT):
    name = p.relative_to(ROOT)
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
