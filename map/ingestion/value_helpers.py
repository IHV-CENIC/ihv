"""Small shared value-normalization helpers for map ingestion."""

from __future__ import annotations

from typing import Any


def optional_str(value: Any) -> str | None:
    """Convert an optional value to ``str`` while preserving ``None``."""
    return str(value) if value is not None else None
