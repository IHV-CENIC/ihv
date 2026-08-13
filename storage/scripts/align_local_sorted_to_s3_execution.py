"""Execute local filesystem changes from sorted-storage alignment plans."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Sequence

from .align_local_sorted_to_s3_contracts import MovePlan as _MovePlan


def apply_plans(plans: Sequence[_MovePlan], *, remove_duplicates: bool) -> None:
    """Apply move plans to the local filesystem.

    Args:
        plans: Alignment plans to execute.
        remove_duplicates: Whether duplicate sources with existing same-sized destinations
            should be deleted.
    """

    for plan in plans:
        if plan.action == "move" and plan.destination is not None:
            move_file(plan.source, plan.destination)
        elif plan.action == "duplicate" and remove_duplicates:
            plan.source.unlink()


def move_file(source: Path, destination: Path) -> None:
    """Move one local source file to its destination, handling case-only renames.

    Args:
        source: Existing local file path.
        destination: Target local file path.

    Raises:
        FileExistsError: If the temporary path for a case-only rename already exists.
    """

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and same_existing_file(source, destination):
        temporary = source.with_name(source.name + ".ihv-align-tmp")
        if temporary.exists():
            raise FileExistsError(f"temporary rename path already exists: {temporary}")
        shutil.move(str(source), str(temporary))
        shutil.move(str(temporary), str(destination))
        return
    shutil.move(str(source), str(destination))


def same_existing_file(left: Path, right: Path) -> bool:
    """Return whether two paths refer to the same existing filesystem entry.

    Args:
        left: First path to compare.
        right: Second path to compare.

    Returns:
        ``True`` when both paths exist and resolve to the same file; otherwise ``False``.
    """

    try:
        return left.exists() and right.exists() and left.samefile(right)
    except OSError:
        return False


def prune_empty_dirs(root: Path) -> None:
    """Remove empty directories below a local root.

    Args:
        root: Directory tree to prune after alignment moves.
    """

    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass


__all__ = [
    "apply_plans",
    "move_file",
    "prune_empty_dirs",
    "same_existing_file",
]
