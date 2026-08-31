"""Regression coverage for repository-wide finite-float normalization."""

from __future__ import annotations

from importlib.util import find_spec

import pytest

from dashboard.thingsboard import block_gdd, block_gdd_telemetry, ksts_daily_summary_gaps
from scripts import numeric_values


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("12.5", 12.5),
        (3, 3.0),
        (True, None),
        (None, None),
        ("not-a-number", None),
        ("NaN", None),
        (float("inf"), None),
    ],
)
def test_finite_float_normalizes_numeric_values(
    value: object,
    expected: float | None,
) -> None:
    """Accept finite numeric input while rejecting booleans and invalid values."""

    assert numeric_values.finite_float(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (-80, -80.0),
        (60, 60.0),
        (-80.1, None),
        (60.1, None),
    ],
)
def test_finite_float_applies_inclusive_bounds(
    value: object,
    expected: float | None,
) -> None:
    """Keep source-owned physical limits inclusive at both endpoints."""

    assert numeric_values.finite_float(value, minimum=-80, maximum=60) == expected


def test_source_adapters_do_not_retain_private_finite_float_copies() -> None:
    """Keep raw conversion in the neutral owner and domain policy in each adapter."""

    assert numeric_values.__all__ == ["finite_float"]
    assert find_spec("dashboard.numeric_values") is None
    assert not hasattr(block_gdd, "_finite")
    assert not hasattr(block_gdd_telemetry, "_finite_value")
    assert not hasattr(ksts_daily_summary_gaps, "_finite_temperature")
