"""Range compression helpers for sorter set reports.

The helpers in this module collapse repeated assignment values into compact spans used by
chunk and seam-summary builders. Seam policy itself lives in
``scripts.ihv_sorter.set_report_gps_seam``.
"""

from __future__ import annotations

from typing import Callable, Sequence, TypeVar

ItemT = TypeVar("ItemT")
ValueT = TypeVar("ValueT")


def compress_value_ranges(
    items: Sequence[ItemT],
    *,
    get_value: Callable[[ItemT], ValueT],
) -> list[tuple[int, int, ValueT, int]]:
    """Compress adjacent items with equal values into range tuples.

    Args:
        items: Ordered items to compress.
        get_value: Callback that extracts the value used for grouping.

    Returns:
        A list of ``(start_idx, end_idx, value, count)`` tuples using 1-based
        inclusive indices.
    """
    ranges: list[tuple[int, int, ValueT, int]] = []
    if not items:
        return ranges

    start_idx = 1
    end_idx = 1
    current = get_value(items[0])
    count = 1

    for idx, item in enumerate(items[1:], start=2):
        value = get_value(item)
        if value == current:
            end_idx = idx
            count += 1
            continue
        ranges.append((start_idx, end_idx, current, count))
        start_idx = idx
        end_idx = idx
        current = value
        count = 1

    ranges.append((start_idx, end_idx, current, count))
    return ranges


__all__ = ["compress_value_ranges"]
