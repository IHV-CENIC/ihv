"""Small shared value-normalization helpers for map ingestion."""

from __future__ import annotations

from typing import Any


def optional_str(value: Any) -> str | None:
    """Convert an optional value to ``str`` while preserving ``None``."""
    return str(value) if value is not None else None


def stripped_text(value: Any) -> str:
    """Normalize an optional report or CLI value to stripped text.

    Args:
        value: Report, catalog, or command-line value that may be missing.

    Returns:
        ``str(value).strip()`` when a value is present, otherwise an empty string.
    """

    return str(value).strip() if value is not None else ""


def optional_stripped_text(value: Any) -> str | None:
    """Return stripped text for present values and ``None`` for blanks.

    Args:
        value: Optional report, timestamp, or catalog value to normalize.

    Returns:
        ``str(value).strip()`` when non-empty, otherwise ``None``.
    """

    text = stripped_text(value)
    return text or None


__all__ = ["optional_str", "optional_stripped_text", "stripped_text"]
