"""Normalize optional text values across repository report and CSV adapters."""

from __future__ import annotations

from typing import Any


def stripped_text(value: Any) -> str:
    """Return stripped text for a present value and an empty string for ``None``.

    Args:
        value: Report, catalog, command-line, or CSV value that may be absent.

    Returns:
        ``str(value).strip()`` when the value is not ``None``, otherwise an empty string.
    """

    return str(value).strip() if value is not None else ""


__all__ = ["stripped_text"]
