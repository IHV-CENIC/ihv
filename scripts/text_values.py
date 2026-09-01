"""Normalize reusable text values and punctuation-insensitive ASCII matching keys."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any


def ascii_alphanumeric_key(value: Any) -> str:
    """Collapse a value to lowercase ASCII letters and digits.

    Args:
        value: Header, tag, label, or source value used for punctuation-insensitive matching.

    Returns:
        Lowercase ASCII letters and digits with every other character removed, or an empty
        string when ``value`` is missing or false-like.
    """

    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def collapsed_text(value: Any) -> str:
    """Return text with surrounding and repeated internal whitespace removed.

    Args:
        value: Inventory, KML, dashboard, or catalog value that may be absent.

    Returns:
        Text with whitespace runs replaced by single spaces, or an empty string when ``value``
        is ``None``.
    """

    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def stripped_text(value: Any) -> str:
    """Return stripped text for a present value and an empty string for ``None``.

    Args:
        value: Report, catalog, command-line, or CSV value that may be absent.

    Returns:
        ``str(value).strip()`` when the value is not ``None``, otherwise an empty string.
    """

    return str(value).strip() if value is not None else ""


def sorted_unique_nonempty_strings(values: Iterable[str]) -> list[str]:
    """Return distinct non-empty strings in sorted order.

    Args:
        values: Strings to deduplicate and sort. Empty strings are omitted; whitespace-only
            strings remain present.

    Returns:
        Distinct non-empty strings in stable sorted order.
    """

    return sorted({value for value in values if value})


__all__ = [
    "ascii_alphanumeric_key",
    "collapsed_text",
    "sorted_unique_nonempty_strings",
    "stripped_text",
]
