"""Root pytest configuration — ensure the repo packages are importable."""

from __future__ import annotations

import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
for path in (repo_root / "scripts", repo_root / "mcp" / "src", repo_root):
    sys.path.insert(0, str(path))
