"""Own reusable local filesystem inspection and cleanup for storage workflows.

The helpers here deliberately exclude move orchestration, dry-run behavior, and audit-row
construction. Alignment and pre-upload reconciliation retain those workflow policies while
sharing fail-closed file comparison, conflict-path allocation, and directory pruning.
"""

from __future__ import annotations

import filecmp
from pathlib import Path


def same_existing_file(left: Path, right: Path) -> bool:
    """Return whether two paths refer to the same existing filesystem entry.

    Args:
        left: First path to compare.
        right: Second path to compare.

    Returns:
        ``True`` when both paths exist and resolve to the same entry; otherwise ``False``.
    """

    try:
        return left.exists() and right.exists() and left.samefile(right)
    except OSError:
        return False


def same_file_contents(left: Path, right: Path) -> bool:
    """Compare two existing regular files by size and complete contents.

    Args:
        left: First candidate file.
        right: Second candidate file.

    Returns:
        ``True`` only when both paths are regular files with identical bytes.
    """

    try:
        if (
            not left.is_file()
            or not right.is_file()
            or left.stat().st_size != right.stat().st_size
        ):
            return False
        return filecmp.cmp(left, right, shallow=False)
    except OSError:
        return False


def unique_path(path: Path) -> Path:
    """Choose a non-existing conflict path without overwriting local data.

    Args:
        path: Preferred destination path.

    Returns:
        ``path`` when unused, otherwise the first available ``.conflict-NNN`` sibling.

    Raises:
        RuntimeError: If no conflict suffix is available within the bounded search.
    """

    if not path.exists():
        return path
    for index in range(1, 10_000):
        candidate = path.with_name(f"{path.name}.conflict-{index:03d}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"could not allocate unique quarantine path for {path}")


def prune_empty_directories(root: Path) -> None:
    """Remove empty directories below a local storage root.

    Args:
        root: Directory tree to prune after local storage actions.
    """

    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass


__all__ = [
    "prune_empty_directories",
    "same_existing_file",
    "same_file_contents",
    "unique_path",
]
