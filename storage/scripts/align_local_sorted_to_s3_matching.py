"""Match local sorted-storage entries to canonical S3 targets."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Sequence

from .align_local_sorted_to_s3_inventory import ObjectEntry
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


def choose_target(
    local: ObjectEntry,
    by_name_size: dict[tuple[str, int], list[ObjectEntry]],
    by_name: dict[str, list[ObjectEntry]],
) -> ObjectEntry | None:
    """Choose the best S3 destination candidate for one local file entry.

    Exact filename-and-size matches win when unique. Filename-only matches are allowed when
    there is a single candidate. Ambiguous candidates are resolved only when one target shares
    the longest normalized trailing path with the local entry.

    Args:
        local: Local file entry to match.
        by_name_size: S3 candidates indexed by filename and size.
        by_name: S3 candidates indexed by filename only.

    Returns:
        The unique best candidate, or `None` when candidates are missing or ambiguous.
    """

    candidates = by_name_size.get((local.name, local.size), [])
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        name_matches = by_name.get(local.name, [])
        if len(name_matches) == 1:
            return name_matches[0]
        candidates = name_matches
    if not candidates:
        return None
    scored = [
        (common_suffix_score(local.relative_path, candidate.relative_path), candidate)
        for candidate in candidates
    ]
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored or scored[0][0] == 0:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]


def normalize_path(path: str) -> str:
    """Return a case-normalized POSIX path for stable local/S3 comparison.

    Args:
        path: Relative POSIX path to normalize.

    Returns:
        A normalized path suitable for exact-match lookup.
    """

    return "/".join(normalize_segment(part) for part in PurePosixPath(path).parts)


def normalize_segment(value: str) -> str:
    """Normalize one path segment for sorted-media matching.

    Args:
        value: One POSIX path segment.

    Returns:
        A case-folded segment.
    """

    return value.casefold()


def common_suffix_score(left: str, right: str) -> int:
    """Count matching normalized path segments from the right-hand side.

    Args:
        left: First relative POSIX path.
        right: Second relative POSIX path.

    Returns:
        Number of trailing path segments that match after normalization.
    """

    left_parts = [normalize_segment(part) for part in PurePosixPath(left).parts]
    right_parts = [normalize_segment(part) for part in PurePosixPath(right).parts]
    score = 0
    for left_part, right_part in zip(
        reversed(left_parts),
        reversed(right_parts),
        strict=False,
    ):
        if left_part != right_part:
            break
        score += 1
    return score
