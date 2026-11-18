"""Find first-party private functions whose name appears only at its definition."""

import ast
from collections import Counter
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dev.tools.python_sources import tracked_python_paths  # noqa: E402

root = Path.cwd()
sources = {}
counts: Counter[str] = Counter()
for full in tracked_python_paths(root, include_tests=True):
    path = full.relative_to(root)
    source = path.read_text()
    sources[path] = source
    counts.update(re.findall(r"\b[A-Za-z_]\w*\b", source))
for path, source in sources.items():
    if path.parts[0] == "tests":
        continue
    for node in ast.parse(source).body:
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("_")
            and not node.name.startswith("__")
            and not node.decorator_list
            and counts[node.name] == 1
        ):
            print(f"{path}:{node.lineno}:{node.name}")
