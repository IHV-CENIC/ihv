"""List the largest Python files in this checkout by line count.

The helper scans the IHV repository recursively, skips virtualenvs, vendored dependencies, and
``__pycache__`` trees, then prints the 50 largest ``.py`` files as ``line-count path`` rows.
It is intentionally small and report-oriented: unreadable files are skipped so one local file
permission problem does not block a size audit.
"""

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
