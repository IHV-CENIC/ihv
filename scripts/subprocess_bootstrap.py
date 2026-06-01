"""Shared repo/MCP bootstrap helpers for operator scripts."""

from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_ROOT = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_ROOT.parent
MCP_SRC = REPO_ROOT / "mcp" / "src"


def ensure_on_sys_path(path: Path | str) -> str:
    """Insert a path at the front of ``sys.path`` when it is not already present."""

    resolved = str(path)
    if resolved not in sys.path:
        sys.path.insert(0, resolved)
    return resolved


def bootstrap_repo_paths() -> None:
    """Ensure the repository root and ``mcp/src`` trees are importable."""

    for path in (REPO_ROOT, MCP_SRC):
        ensure_on_sys_path(path)


def load_run_text_command():
    """Import and return the shared subprocess helper after bootstrapping paths."""

    bootstrap_repo_paths()

    from ihv.subprocess_helpers import run_text_command

    return run_text_command


__all__ = [
    "MCP_SRC",
    "REPO_ROOT",
    "SCRIPTS_ROOT",
    "bootstrap_repo_paths",
    "ensure_on_sys_path",
    "load_run_text_command",
]
