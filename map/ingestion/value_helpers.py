"""Small shared value-normalization helpers for map ingestion."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from scripts.numeric_values import int_or_default as _int_or_default


def mapping_or_empty(value: Any) -> Mapping[str, Any]:
    """Return a mapping value without requiring callers to branch on malformed fields.

    Args:
        value: Report or metadata value expected to contain a mapping.

    Returns:
        The supplied mapping, or an empty mapping when the value has another shape.
    """

    return value if isinstance(value, Mapping) else {}


def nonnegative_int_or_none(value: Any) -> int | None:
    """Coerce a loose metadata value to a non-negative integer when possible.

    Args:
        value: Report or metadata value expected to represent a zero-based count or index.

    Returns:
        The parsed integer when it is non-negative, otherwise ``None``.
    """

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def identifier_slug(value: Any) -> str:
    """Normalize an optional identifier value to a lowercase ASCII slug.

    Args:
        value: Value used to build a stable map-ingestion identifier.

    Returns:
        Lowercase ASCII letters and digits separated by single hyphens, or an empty string
        when the value is missing, false-like, or contains no usable characters.
    """

    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def report_text(value: Any) -> str:
    """Normalize a report value to stripped text while treating false-like values as blank.

    Args:
        value: Report or metadata value that may be absent or false-like.

    Returns:
        Stripped text, or an empty string when the value is false-like.
    """

    return str(value or "").strip()


def markdown_report_cell(value: Any) -> str:
    """Normalize and escape one report value for a single-line Markdown table cell.

    Sorted-media derivative reports use empty cells for false-like values and escape both
    backslashes and pipes after stripping surrounding whitespace. Keeping that exact policy
    beside :func:`report_text` prevents independently rendered artifacts from drifting.

    Args:
        value: Report or metadata value to normalize and escape.

    Returns:
        Single-line report text with Markdown backslash and pipe escaping.
    """

    return report_text(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def percentage_or_zero(count: int, total: int) -> float:
    """Return a one-decimal percentage with zero as the empty-total fallback.

    Spatial and split-candidate reports publish numeric percentages even when their evidence
    totals are empty. Keeping the denominator guard and rounding in one owner ensures those
    independently built payloads retain the same scalar contract.

    Args:
        count: Number of observations represented by the percentage.
        total: Total observation count used as the denominator.

    Returns:
        ``count / total * 100`` rounded to one decimal place, or ``0.0`` when ``total`` is not
        positive.
    """

    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


def positive_int_or_zero(value: Any) -> int:
    """Coerce a payload value to a positive integer, with zero as the safe fallback.

    Split-candidate and spatial-analysis reports use zero for malformed, absent, zero, and
    negative count values. This keeps their count filtering deterministic without treating
    untrusted payload data as a valid observation.

    Args:
        value: Report or metadata value expected to represent a positive count.

    Returns:
        The parsed integer when it is greater than zero; otherwise ``0``.
    """

    parsed = _int_or_default(value)
    return parsed if parsed > 0 else 0


__all__ = [
    "identifier_slug",
    "markdown_report_cell",
    "mapping_or_empty",
    "nonnegative_int_or_none",
    "percentage_or_zero",
    "positive_int_or_zero",
    "report_text",
]
