"""List Python files by line count, skipping pycache."""
import os
from pathlib import Path

root = Path("/Users/josephording/Downloads/ihv")
results = []
for p in root.rglob("*.py"):
    if "__pycache__" in p.parts:
        continue
    if ".venv" in p.parts or "node_modules" in p.parts or "_vendor" in p.parts:
        continue
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").count("\n")
        results.append((lines, p.relative_to(root)))
    except OSError:
        pass

results.sort(reverse=True)
for lines, path in results[:50]:
    print(f"{lines:5d}  {path}")
