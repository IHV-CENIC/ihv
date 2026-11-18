"""Shared helpers for detecting unset or placeholder configuration values."""

from __future__ import annotations


def is_placeholder(value: str | None) -> bool:
    """Return whether a config string is missing or still uses a placeholder value."""
    if value is None:
        return True
    stripped = value.strip()
    return not stripped or stripped.startswith("replace-with")
