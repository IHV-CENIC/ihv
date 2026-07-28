"""Validate scalar fields shared by independent map-ingestion contracts.

Dataset and operator-note contracts own their required fields and schema-specific validation.
This module owns only the invariant enum-membership and ISO-8601 timestamp checks, so callers
preserve their public record types and error messages without duplicating scalar rules.
"""

from __future__ import annotations

from datetime import datetime

from map.ingestion.validation import ValidationError


def validate_enum(field: str, value: str, allowed: set[str]) -> None:
    """Require a scalar field value to belong to its allowed enum set.

    Args:
        field: Contract field name included in a validation error.
        value: Candidate field value.
        allowed: Permitted values for the field.

    Raises:
        ValidationError: If ``value`` is not a member of ``allowed``.
    """

    if value not in allowed:
        allowed_values = ", ".join(sorted(allowed))
        raise ValidationError(f"{field} must be one of: {allowed_values}")


def validate_timestamp(field: str, value: str) -> None:
    """Require a scalar field to contain an ISO-8601 timestamp.

    Args:
        field: Contract field name included in a validation error.
        value: Candidate ISO-8601 timestamp, accepting a trailing ``Z`` UTC marker.

    Raises:
        ValidationError: If ``value`` cannot be parsed as an ISO-8601 timestamp.
    """

    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} must be an ISO-8601 timestamp") from exc


__all__ = ["validate_enum", "validate_timestamp"]
