"""Helper modules for the unsorted-media sorter."""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_repo_import_paths() -> None:
    """Ensure shared repo packages remain importable from sorter modules."""
    repo_root = Path(__file__).resolve().parents[2]
    for path in (repo_root, repo_root / "mcp" / "src"):
        resolved = str(path)
        if path.is_dir() and resolved not in sys.path:
            sys.path.insert(0, resolved)


ensure_repo_import_paths()


__all__ = ["ensure_repo_import_paths"]
