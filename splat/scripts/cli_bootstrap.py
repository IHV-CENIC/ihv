"""Shared bootstrap helpers for standalone splat Python entry scripts."""

from __future__ import annotations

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
    scripts_root = Path(script_file).resolve().parents[1]
    return run_path(str(scripts_root / "cli_utils.py"))


__all__ = ["load_cli_utils"]
