"""Shared safe field access helpers for sorter report-style payloads.

The helpers in this module normalize untyped mapping-like values and provide small typed
accessors for text and integer fields.
"""

from __future__ import annotations

from typing import Any


def as_dict(value: object) -> dict[str, Any]:
    """Return a dict payload when the input is a mapping.

    Args:
        value: Arbitrary object that may or may not be a mapping.

    Returns:
        The original dict when available, otherwise an empty mapping.
    """
    return value if isinstance(value, dict) else {}


def text_field(
    source: object,
    key: str,
    *,
    default: str = "",
) -> str:
    """Read one mapping field as text.

    Args:
        source: Mapping-like object containing the field.
        key: Field name to read.
        default: Fallback text when the field is missing.

    Returns:
        The field value rendered as text.
    """
    return str(as_dict(source).get(key) or default)


def int_field(
    source: object,
    key: str,
    *,
    default: int = 0,
) -> int:
    """Read one mapping field as an integer.

    Args:
        source: Mapping-like object containing the field.
        key: Field name to read.
        default: Fallback integer when the field is missing.

    Returns:
        The field value parsed as an integer or ``default``.
    """
    try:
        return int(as_dict(source).get(key) or default)
    except Exception:
        return default
