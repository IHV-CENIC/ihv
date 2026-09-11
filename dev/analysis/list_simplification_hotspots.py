"""Rank tracked first-party shell and frontend files by source size."""

from pathlib import Path
import subprocess

paths = subprocess.check_output(["git", "ls-files", "-z"], text=True).split("\0")
ranked = []
for raw in paths:
    path = Path(raw)
    if path.suffix not in {".sh", ".js", ".ts", ".tsx"}:
        continue
    if any(
        part in {"_vendor", "metadata", "reference", "tmp", "node_modules", "tests"}
        for part in path.parts
    ):
        continue
    if path.is_file():
        ranked.append((len(path.read_text().splitlines()), raw))
for count, name in sorted(ranked, reverse=True)[:35]:
    print(f"{count:5} {name}")
