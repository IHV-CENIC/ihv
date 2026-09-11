"""Define the byte windows shared by S3 and standalone remote content checks."""

from __future__ import annotations


SAMPLE_BYTES = 64 * 1024


def sampled_ranges(size: int) -> list[tuple[int, int]]:
    """Return inclusive beginning, middle, and ending sample ranges.

    Args:
        size: Object size in bytes.

    Returns:
        Ranges ordered by start offset, with duplicate starts removed. Ranges
        can overlap. Sizes at or below one sample return one range; zero and
        negative sizes retain the existing ``(0, 0)`` sentinel.
    """

    if size <= SAMPLE_BYTES:
        return [(0, max(size - 1, 0))]
    starts = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
    return [(start, min(size - 1, start + SAMPLE_BYTES - 1)) for start in sorted(starts)]
