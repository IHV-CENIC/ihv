"""Apply GIS placeholder, EUI-hint, and fix-label policy to normalized text."""

from __future__ import annotations

import re
from typing import Any

from scripts.text_values import collapsed_text as _collapsed_text


def normalize_optional_text(value: str | None) -> str | None:
    """Normalize text and treat empty or dash placeholders as missing."""
    normalized = _collapsed_text(value)
    if not normalized or normalized == "-":
        return None
    return normalized


def normalize_block(value: str | None) -> str | None:
    """Normalize a GIS block label while preserving missing values."""
    return normalize_optional_text(value)


def normalize_eui_hint(value: Any) -> str | None:
    """Normalize a partial dev-eui hint and treat placeholder text as missing."""
    normalized = _collapsed_text(value).lower()
    if not normalized or normalized == "not seen":
        return None
    return normalized


def clean_fix_value(value: Any) -> str:
    """Normalize a field-fix label and reject embedded metadata blobs."""

    normalized = _collapsed_text(value)
    if not normalized or re.search(r"\bEUID\s*:", normalized, re.IGNORECASE):
        return ""
    return normalized
