"""Provide the schema-agnostic validation error for map-ingestion records."""

from __future__ import annotations


class ValidationError(ValueError):
    """Raised when a map-ingestion record or query violates its declared contract."""


__all__ = ["ValidationError"]
