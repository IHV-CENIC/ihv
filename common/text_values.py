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


def identifier_slug(value: Any) -> str:
    """Normalize an optional identifier to lowercase ASCII slug text.

    Args:
        value: Value used to build a stable identifier, path, Job name, or label.

    Returns:
        Lowercase ASCII letters and digits separated by single hyphens, or an empty string
        when the value is missing, false-like, or contains no usable characters.
    """

    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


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


def report_text(value: Any) -> str:
    """Return stripped text while treating every false-like value as blank.

    Args:
        value: Report or metadata value that may be absent or false-like.

    Returns:
        Stripped text, or an empty string when the value is false-like.
    """

    return str(value or "").strip()


def markdown_report_cell(value: Any) -> str:
    """Normalize and escape one false-like-aware Markdown report cell.

    Args:
        value: Report or metadata value to normalize and escape.

    Returns:
        Single-line report text with Markdown backslash and pipe escaping, or an empty string
        for false-like values.
    """

    return report_text(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def optional_str(value: Any) -> str | None:
    """Convert a present value to text while preserving ``None``.

    Args:
        value: Catalog, report, or provider value that may be absent.

    Returns:
        ``str(value)`` when present, otherwise ``None``. Whitespace and false-like values are
        preserved by normal string conversion.
    """

    return str(value) if value is not None else None


def optional_stripped_text(value: Any) -> str | None:
    """Return stripped text for present values and ``None`` for blanks.

    Args:
        value: Optional report, timestamp, catalog, or classification value.

    Returns:
        ``str(value).strip()`` when non-empty, otherwise ``None``.
    """

    text = stripped_text(value)
    return text or None


def nonempty_string_or_none(value: Any) -> str | None:
    """Return stripped text only when the supplied value is already a string.

    Args:
        value: Decoded or provider-supplied value that may contain optional text.

    Returns:
        Stripped text, or ``None`` for blanks and non-string values.
    """

    if not isinstance(value, str):
        return None
    return value.strip() or None


def unique_stripped_texts(values: Iterable[Any]) -> list[str]:
    """Return distinct non-empty stripped texts in first-seen order.

    Args:
        values: Report, catalog, or command-line values to normalize and deduplicate.

    Returns:
        Normalized texts with blanks removed and the first occurrence retained.
    """

    selected: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = stripped_text(value)
        if not text or text in seen:
            continue
        selected.append(text)
        seen.add(text)
    return selected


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
    "identifier_slug",
    "markdown_report_cell",
    "nonempty_string_or_none",
    "optional_str",
    "optional_stripped_text",
    "report_text",
    "sorted_unique_nonempty_strings",
    "stripped_text",
    "unique_stripped_texts",
]
