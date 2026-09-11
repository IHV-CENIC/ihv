"""Find first-party private functions whose name appears only at its definition."""

import ast
from collections import Counter
from pathlib import Path
import re
import subprocess

paths = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py"], text=True).split("\0")
sources = {}
counts: Counter[str] = Counter()
for raw in paths:
    path = Path(raw)
    if (
        not raw
        or not path.is_file()
        or any(part in {"_vendor", "metadata", "reference", "tmp"} for part in path.parts)
    ):
        continue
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
