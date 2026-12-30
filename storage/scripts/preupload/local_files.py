"""Own reusable local filesystem inspection and cleanup for storage workflows.

The helpers here deliberately exclude move orchestration, dry-run behavior, and audit-row
construction. Pre-upload reconciliation retains those workflow policies while sharing
fail-closed file comparison, conflict-path allocation, and directory pruning. The report
history and the duplicate removal read file state through ``regular_stat``.
"""

from __future__ import annotations

import os
from pathlib import Path
import stat


def regular_stat(path: Path) -> os.stat_result | None:
    """Return the ``lstat`` of a regular file, or ``None`` for a link, a folder, or no file.

    Args:
        path: File to inspect. A symbolic link is not followed.

    Returns:
        The status of the file, or ``None`` when it is not a regular file or cannot be read.
    """

    try:
        info = path.lstat()
    except OSError:
        return None
    return info if stat.S_ISREG(info.st_mode) else None


def same_file_contents(left: Path, right: Path) -> bool:
    """Compare two existing regular files by size and complete contents.

    The bytes are read on each call. ``filecmp.cmp`` caches its result by size and
    modification time, so it can match a file that was rewritten with both kept.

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
        with left.open("rb") as left_stream, right.open("rb") as right_stream:
            while True:
                chunk = left_stream.read(1024 * 1024)
                if chunk != right_stream.read(1024 * 1024):
                    return False
                if not chunk:
                    return True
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
    "same_file_contents",
    "unique_path",
]
