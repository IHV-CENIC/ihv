"""Build deterministic value-count summaries for repository reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable


def sorted_string_counts(values: Iterable[object]) -> dict[str, int]:
    """Count string-coerced values and order the resulting keys lexically.

    Args:
        values: Report values to coerce with ``str`` before counting.

    Returns:
        Counts keyed by the coerced strings in lexical key order.
    """

    return dict(sorted(Counter(str(value) for value in values).items()))


__all__ = ["sorted_string_counts"]
