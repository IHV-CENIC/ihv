"""Regression coverage for repository-wide finite numeric normalization."""

from __future__ import annotations

from importlib.util import find_spec

import pytest

from dashboard.influxdb import fleet_backfill_packets, fleet_backfill_serialization
from dashboard.thingsboard import block_gdd, block_gdd_telemetry, ksts_daily_summary_gaps
from ihv import index_papers, indexer_cli_arguments, indexer_cli_runner
from map.ingestion import (
    dagster_asset_payloads,
    dagster_production_payloads,
    dagster_report_writers,
    dagster_sorted_registration,
)
from map.sensor_ingestion import influx_history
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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("42", 42),
        (42.0, 42),
        (-3, -3),
        (True, None),
        (2.5, None),
        ("NaN", None),
        (float("inf"), None),
        ("not-a-number", None),
    ],
)
def test_exact_int_normalizes_only_finite_integral_values(
    value: object,
    expected: int | None,
) -> None:
    """Accept exact numeric values while rejecting fractions and non-finite input."""

    assert numeric_values.exact_int(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, None),
        (-3, None),
        (4, 4),
        ("4", 4),
    ],
)
def test_positive_int_or_none_normalizes_bounded_limits(
    value: object,
    expected: int | None,
) -> None:
    """Preserve positive limits while treating zero and negatives as unbounded."""

    assert numeric_values.positive_int_or_none(value) == expected


def test_source_adapters_use_repository_finite_numeric_owners() -> None:
    """Keep conversion policy local and finite/integral mechanics in the neutral owner."""

    assert numeric_values.__all__ == [
        "exact_int",
        "finite_float",
        "positive_int_or_none",
    ]
    assert find_spec("dashboard.numeric_values") is None
    assert not hasattr(block_gdd, "_finite")
    assert not hasattr(block_gdd_telemetry, "_finite_value")
    assert not hasattr(ksts_daily_summary_gaps, "_finite_temperature")
    assert fleet_backfill_packets._exact_int is numeric_values.exact_int
    assert fleet_backfill_serialization._exact_int is numeric_values.exact_int
    assert influx_history._exact_int is numeric_values.exact_int
    assert influx_history._finite_float is numeric_values.finite_float
    assert not hasattr(indexer_cli_arguments, "positive_int_or_none")
    assert not hasattr(dagster_report_writers, "positive_int_or_none")
    for consumer in (
        index_papers,
        indexer_cli_runner,
        dagster_asset_payloads,
        dagster_production_payloads,
        dagster_sorted_registration,
    ):
        assert consumer._positive_int_or_none is numeric_values.positive_int_or_none
