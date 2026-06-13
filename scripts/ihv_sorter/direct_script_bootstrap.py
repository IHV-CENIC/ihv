"""Direct-execution bootstrap for sorter modules."""

from __future__ import annotations

import sys
from pathlib import Path


SORTER_ROOT = Path(__file__).resolve().parent
SCRIPTS_ROOT = SORTER_ROOT.parent
REPO_ROOT = SCRIPTS_ROOT.parent
MCP_SRC = REPO_ROOT / "mcp" / "src"


def ensure_on_sys_path(path: Path | str) -> str:
    """Insert a path at the front of ``sys.path`` when it is not already present."""

    resolved = str(path)
    if resolved not in sys.path:
        sys.path.insert(0, resolved)
    return resolved


def bootstrap_sorter_paths() -> None:
    """Ensure sorter CLI imports work from package imports and direct script execution."""

    for path in reversed((REPO_ROOT, MCP_SRC, SCRIPTS_ROOT, SORTER_ROOT)):
        if Path(path).is_dir():
            ensure_on_sys_path(path)


__all__ = [
    "MCP_SRC",
    "REPO_ROOT",
    "SCRIPTS_ROOT",
    "SORTER_ROOT",
    "bootstrap_sorter_paths",
    "ensure_on_sys_path",
]
