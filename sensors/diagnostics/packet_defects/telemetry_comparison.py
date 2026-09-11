"""Compare Atmos recovery expectations with stored telemetry at one timestamp."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _value_matches(actual: Any, expected: object) -> bool:
    """Compare numeric readings with tolerance and other values as exact strings.

    Args:
        actual: Stored telemetry value, including numeric strings.
        expected: Value emitted by the Atmos normalizer.

    Returns:
        Whether the values match. Booleans use string comparison.
    """

    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return math.isclose(float(actual), expected, rel_tol=1e-9, abs_tol=1e-9)
        except (ValueError, TypeError):
            return False
    return str(actual) == str(expected)


def mismatched_telemetry_keys(
    stored: Mapping[str, Sequence[Mapping[str, Any]]],
    expected: Mapping[str, object],
    timestamp_ms: int,
) -> list[str]:
    """Find expected keys without a matching stored value at the exact timestamp.

    Args:
        stored: Telemetry rows grouped by key, as returned by ThingsBoard.
        expected: Normalizer output in report order.
        timestamp_ms: Original packet timestamp in milliseconds.

    Returns:
        Missing or mismatched keys in expected-key order. Any matching row
        satisfies a key; unrelated timestamps and extra keys are ignored.
    """

    return [
        key
        for key, value in expected.items()
        if not any(
            row.get("ts") == timestamp_ms and _value_matches(row.get("value"), value)
            for row in stored.get(key, [])
        )
    ]
