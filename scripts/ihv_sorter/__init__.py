"""Helper modules for the unsorted-media sorter."""

from __future__ import annotations

from .direct_script_bootstrap import bootstrap_sorter_paths


def ensure_repo_import_paths() -> None:
    """Ensure shared repo packages remain importable from sorter modules."""

    bootstrap_sorter_paths()


ensure_repo_import_paths()


__all__ = ["bootstrap_sorter_paths", "ensure_repo_import_paths"]
