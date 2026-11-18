"""Validate fields shared by independent map-ingestion contracts.

Dataset and operator-note contracts own their required-field lists and schema-specific
validation. This module owns the invariant presence, enum-membership, and ISO-8601 timestamp
checks so callers preserve their public record types and diagnostics without duplicating field
rules.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from ingestion.contracts.validation import ValidationError


def validate_required_fields(
    data: Mapping[str, object],
    required_fields: Sequence[str],
    *,
    record_kind: str,
) -> None:
    """Require every named record field to contain a truthy value.

    Args:
        data: Candidate record mapping.
        required_fields: Field names to validate in diagnostic order.
        record_kind: Record label included in the validation error.

    Raises:
        ValidationError: If any required field is missing or falsey.
    """

    missing = [field for field in required_fields if not data.get(field)]
    if missing:
        raise ValidationError(f"missing required {record_kind} fields: {', '.join(missing)}")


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


__all__ = ["validate_enum", "validate_required_fields", "validate_timestamp"]
