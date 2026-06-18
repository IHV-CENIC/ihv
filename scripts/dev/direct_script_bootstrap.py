"""Bootstrap repository imports for directly executed development scripts.

Dev utilities under ``scripts/dev`` are often run as files, for example
``python scripts/dev/audit_cluster.py``. In that mode Python places the script directory on
``sys.path`` rather than the repository root, so package-style imports such as
``scripts.dev.registry_secret_helpers`` are not available until the root is inserted.
"""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def bootstrap_repo_root() -> None:
    """Ensure the repository root is importable when a dev script is run directly.

    The helper is idempotent: callers can invoke it from both package-import and direct-script
    branches without duplicating the root path. It mutates ``sys.path`` only when the resolved
    repository root is missing.
    """

    resolved = str(REPO_ROOT)
    if resolved not in sys.path:
        sys.path.insert(0, resolved)


__all__ = [
    "REPO_ROOT",
    "bootstrap_repo_root",
]
