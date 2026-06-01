"""Shared summary-building helpers for map-ingestion reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable


def sorted_string_counts(values: Iterable[object]) -> dict[str, int]:
    """Count values after string coercion and return the counts sorted by key."""

    return dict(sorted(Counter(str(value) for value in values).items()))
