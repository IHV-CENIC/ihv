"""Root pytest configuration for repo-local package imports.

Pytest loads this module before collecting tests so the repository packages and MCP source tree
are importable without requiring an editable install.
"""

from __future__ import annotations

import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
for path in (
    repo_root / "mcp" / "src",
    repo_root,
):
    sys.path.insert(0, str(path))
