"""Provide schema-agnostic validation primitives for map-ingestion records.

Dataset and operator-note contracts own their independent schema rules.  This module only
provides the common exception type and timestamp format that both record types expose to their
callers.
"""

from __future__ import annotations

from datetime import datetime, timezone


class ValidationError(ValueError):
    """Raised when a map-ingestion record or query violates its declared contract."""


def utc_timestamp() -> str:
    """Return an ISO-8601 UTC timestamp suitable for persisted catalog metadata."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


__all__ = ["ValidationError", "utc_timestamp"]
