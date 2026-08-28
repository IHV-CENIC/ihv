"""Normalize capture-source labels used by map paths and classification."""

from __future__ import annotations

import re
from typing import Any


def normalize_source(value: Any) -> str:
    """Normalize known device-labelled sources while preserving other tokens.

    iPhone exports are commonly stored under device-labelled folders such as
    ``iphone16`` while the catalog source contract uses the stable ``iphone``
    value. Sony A7CR labels similarly normalize to ``a7cr``. Other source
    labels retain their lower-cased spelling so noncanonical values remain
    visible to review.

    Args:
        value: Raw source label from a path, inventory entry, or metadata payload.

    Returns:
        The canonical catalog source label, or ``"unknown"`` for an empty value.
    """

    source = str(value or "").strip().lower()
    compact = re.sub(r"[^a-z0-9]+", "", source)
    if compact in {"a7cr", "sonya7cr"}:
        return "a7cr"
    if compact.startswith("iphone"):
        return "iphone"
    if compact in {"metaglasses", "raybanmeta", "raybanmetaglasses"}:
        return "glasses"
    if compact in {"androidphone", "phone"}:
        return "phone"
    return source or "unknown"


__all__ = ["normalize_source"]
