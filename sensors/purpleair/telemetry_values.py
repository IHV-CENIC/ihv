"""Validate and normalize primitive values shared by PurpleAir telemetry boundaries."""

from __future__ import annotations

from datetime import datetime

from common.io.json_helpers import required_json_text as _required_json_text
from common.values.time_helpers import parse_aware_rfc3339_utc


def parse_sensor_timestamp(value: object) -> datetime:
    """Parse the UTC timestamp emitted by supported PurpleAir firmware.

    PurpleAir documents ``DateTime`` as ISO-8601 UTC. Deployed firmware has also emitted the
    same timestamp with slash-separated dates and a lowercase ``z``, so both representations
    are accepted without inventing a collection time.

    Args:
        value: Candidate PurpleAir ``DateTime`` value.

    Returns:
        Parsed timestamp normalized to UTC.

    Raises:
        ValueError: If the value is empty, malformed, or timezone-naive.
    """

    normalized = _required_json_text(
        value,
        "DateTime",
        error_message="PurpleAir payload requires a non-empty DateTime",
    ).replace("/", "-")
    if normalized.endswith(("Z", "z")):
        normalized = f"{normalized[:-1]}+00:00"
    try:
        return parse_aware_rfc3339_utc(normalized)
    except ValueError as error:
        if str(error) == "timestamps must include a timezone":
            raise ValueError("PurpleAir DateTime must include a timezone") from error
        raise


def required_nonnegative_integer(value: object, *, error_message: str) -> int:
    """Return a strict non-negative integer or raise a caller-specific error.

    Args:
        value: Candidate source timestamp or canonical sink timestamp.
        error_message: Boundary-specific diagnostic used when validation fails.

    Returns:
        The original integer when it is non-boolean and non-negative.

    Raises:
        ValueError: If ``value`` is a boolean, non-integer, or negative integer.
    """

    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(error_message)
    return value


__all__ = ["parse_sensor_timestamp", "required_nonnegative_integer"]
