"""Shared bootstrap helpers for standalone splat Python entry scripts."""

from __future__ import annotations

import sys
from pathlib import Path
from runpy import run_path
from typing import Any


def load_cli_utils(script_file: str | Path) -> dict[str, Any]:
    """Load ``cli_utils.py`` for a standalone script using only file paths.

    Args:
        script_file: Path to the calling script.

    Returns:
        The globals dictionary produced by executing ``cli_utils.py``.
    """
    repo_root = Path(__file__).resolve().parents[2]
    for path in (repo_root / "mcp" / "src", repo_root):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))

    scripts_root = Path(script_file).resolve().parents[1]
    candidate = scripts_root / "cli_utils.py"
    if candidate.is_file():
        return run_path(str(candidate))

    fallback = scripts_root.parent / "splat" / "scripts" / "cli_utils.py"
    if fallback.is_file():
        return run_path(str(fallback))

    return run_path(str(candidate))


__all__ = ["load_cli_utils"]
