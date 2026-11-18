"""Apply GIS placeholder, EUI-hint, and fix-label policy to normalized text.

Block labels use the same blank-and-dash placeholder contract as other optional GIS text, so
their consumers import :func:`normalize_optional_text` directly instead of a block-named alias.
"""

from __future__ import annotations

import re
from typing import Any

from common.values.text_values import collapsed_text as _collapsed_text


def normalize_optional_text(value: str | None) -> str | None:
    """Normalize optional GIS text and treat blank or dash placeholders as missing.

    Args:
        value: Optional block, slope, fix, or other GIS field value.

    Returns:
        Whitespace-collapsed text, or ``None`` when the value is blank or exactly ``-``.
    """
    normalized = _collapsed_text(value)
    if not normalized or normalized == "-":
        return None
    return normalized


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
