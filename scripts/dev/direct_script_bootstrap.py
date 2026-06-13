"""Direct-execution bootstrap for development utility scripts."""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def bootstrap_repo_root() -> None:
    """Ensure the repository root is importable when a dev script is run directly."""
    resolved = str(REPO_ROOT)
    if resolved not in sys.path:
        sys.path.insert(0, resolved)


__all__ = [
    "REPO_ROOT",
    "bootstrap_repo_root",
]
