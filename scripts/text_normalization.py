"""Shared helpers for collapsing whitespace and normalizing simple GIS text hints."""

from __future__ import annotations

from typing import Any


def normalize_text(value: Any) -> str:
    """Collapse whitespace and coerce missing values to an empty string."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def normalize_optional_text(value: str | None) -> str | None:
    """Normalize text and treat empty or dash placeholders as missing."""
    normalized = normalize_text(value)
    if not normalized or normalized == "-":
        return None
    return normalized


def normalize_block(value: str | None) -> str | None:
    """Normalize a GIS block label while preserving missing values.

    Args:
        value: Raw block label text from CSV, KML, or report inputs.

    Returns:
        The normalized block label with whitespace collapsed, or None if missing.
    """
    return normalize_optional_text(value)


def normalize_eui_hint(value: Any) -> str | None:
    """Normalize a partial dev-eui hint and treat placeholder text as missing."""
    normalized = normalize_text(value).lower()
    if not normalized or normalized == "not seen":
        return None
    return normalized
