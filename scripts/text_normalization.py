"""Shared helpers for collapsing whitespace and normalizing simple GIS text hints."""

from __future__ import annotations

from typing import Any


def normalize_text(value: Any) -> str:
    """Collapse whitespace and coerce missing values to an empty string."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def normalize_eui_hint(value: Any) -> str | None:
    """Normalize a partial dev-eui hint and treat placeholder text as missing."""
    normalized = normalize_text(value).lower()
    if not normalized or normalized == "not seen":
        return None
    return normalized
