"""Build deterministic value-count summaries for repository reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable


def format_count(
    value: int | str | None,
    singular_unit: str,
    plural_unit: str,
    *,
    group_thousands: bool = False,
) -> str:
    """Format one count with caller-owned singular and plural units.

    Args:
        value: Integer or integer text; absent and false-like values select zero.
        singular_unit: Unit used when the normalized count is exactly one.
        plural_unit: Unit used for every other normalized count.
        group_thousands: Whether to insert comma thousands separators.

    Returns:
        Normalized count followed by the selected unit.

    Raises:
        TypeError: If ``value`` cannot be converted to an integer.
        ValueError: If ``value`` cannot be converted to an integer.
    """

    count = int(value or 0)
    count_text = f"{count:,}" if group_thousands else str(count)
    unit = singular_unit if count == 1 else plural_unit
    return f"{count_text} {unit}"


def sorted_string_counts(values: Iterable[object]) -> dict[str, int]:
    """Count string-coerced values and order the resulting keys lexically.

    Args:
        values: Report values to coerce with ``str`` before counting.

    Returns:
        Counts keyed by the coerced strings in lexical key order.
    """

    return dict(sorted(Counter(str(value) for value in values).items()))


__all__ = ["format_count", "sorted_string_counts"]
