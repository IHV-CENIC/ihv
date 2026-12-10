"""Match local sorted-storage paths to applied S3 prefix moves."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Sequence

from .align_local_sorted_to_s3_report import PrefixMove


def matching_prefix_move(
    relative_path: str,
    prefix_moves: Sequence[PrefixMove],
) -> PrefixMove | None:
    """Return the deepest matching prefix move for a relative local path.

    Args:
        relative_path: Local file path relative to the sorted `BLOCKS` root.
        prefix_moves: Candidate prefix moves. The deepest source prefix wins.

    Returns:
        The first source prefix that contains `relative_path`, or `None` when no move applies.
    """

    ordered_moves = sorted(
        prefix_moves,
        key=lambda item: len(PurePosixPath(item.source_prefix).parts),
        reverse=True,
    )
    for prefix_move in ordered_moves:
        source = prefix_move.source_prefix
        if relative_path == source or relative_path.startswith(source + "/"):
            return prefix_move
    return None
