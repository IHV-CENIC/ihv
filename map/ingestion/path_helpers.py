"""Normalize path values shared by map-ingestion owners."""

from __future__ import annotations

from pathlib import Path


def relative_parent_path(relative_path: str) -> str:
    """Return a relative path's parent, using an empty string for the current directory.

    Args:
        relative_path: Relative object or report path.

    Returns:
        Normalized parent path, or an empty string for a top-level path.
    """

    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


__all__ = ["relative_parent_path"]
