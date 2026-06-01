"""Shared bootstrap helpers for standalone splat Python entry scripts."""

from __future__ import annotations

import sys
from pathlib import Path
from runpy import run_path
from typing import Any


def load_cli_utils(script_file: str | Path) -> dict[str, Any]:
    """Load the sibling ``cli_utils.py`` for a standalone script.

    Args:
        script_file: Path to the calling script.

    Returns:
        The globals dictionary produced by executing the sibling ``cli_utils.py``.
    """
    repo_root = Path(__file__).resolve().parents[2]
    for path in (repo_root / "mcp" / "src", repo_root):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))

    cli_utils_path = Path(script_file).resolve().with_name("cli_utils.py")
    return run_path(str(cli_utils_path))


__all__ = ["load_cli_utils"]
