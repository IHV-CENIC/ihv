"""Regression coverage for repository-wide numeric normalization."""

from __future__ import annotations

from importlib.util import find_spec

import pytest

from sensors.chirpstack.local_archive import payloads as archive_payloads
from sensors.influxdb import fleet_backfill_packets, fleet_backfill_serialization
from sensors.purpleair import api_telemetry as purpleair_api_telemetry
from sensors.purpleair import telemetry as purpleair_telemetry
from sensors.purpleair import telemetry_values as purpleair_telemetry_values
from sensors.thingsboard import (
    block_gdd,
    block_gdd_telemetry,
    ksts_daily_summary_gaps,
    weather_gov_telemetry,
)
from ihv import index_papers, indexer_artifact_arguments, indexer_cli_runner
from ingestion import (
    altitude_summaries,
    direct_odm_batch_profiles,
    filename_metadata,
    i360_embedded_metadata,
    review_table_split_rows,
    sorted_media_tag_mismatch_rows,
    sorted_media_tag_mismatch_values,
    sorted_split_candidate_plan,
    sorted_split_media_assignment,
    spatial_best_fit,
    split_candidate_policy,
    split_candidate_sections,
    split_candidates,
)
from ingestion.dagster import (
    dagster_asset_payloads,
    dagster_production_payloads,
    dagster_report_writers,
    dagster_sorted_registration,
)
from ingestion.sensors import influx_history
from common import numeric_values
from ingestion.sorter import set_reuse_refresh_policy as sorter_set_reuse_refresh_policy


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (-3, -3),
        (2.5, 2.5),
        (True, None),
        ("2.5", None),
        (None, None),
        (float("nan"), None),
        (float("inf"), None),
    ],
)
def test_finite_number_preserves_only_native_numeric_values(
    value: object,
    expected: int | float | None,
) -> None:
    """Preserve integer/float types while rejecting coercion and non-finite values."""

    assert numeric_values.finite_number(value) == expected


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
        (None, -1),
        ("", -1),
        ("not-an-integer", -1),
        (0, 0),
        (-3, -3),
        ("4", 4),
        (3.9, 3),
        (True, 1),
    ],
)
def test_int_or_default_preserves_builtin_integer_coercion(
    value: object,
    expected: int,
) -> None:
    """Share invalid fallback without narrowing int's boolean or truncation behavior."""

    assert numeric_values.int_or_default(value, default=-1) == expected


def test_int_or_default_preserves_non_finite_overflow() -> None:
    """Do not hide overflow that the retired local converters also propagated."""

    with pytest.raises(OverflowError):
        numeric_values.int_or_default(float("inf"))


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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("8", 8),
        (3.9, 3),
        (0, 0),
        (-2, None),
        (None, None),
        ("bad", None),
    ],
)
def test_nonnegative_int_or_none_preserves_loose_count_coercion(
    value: object,
    expected: int | None,
) -> None:
    """Accept zero and truncating conversion while rejecting invalid and negative values."""

    assert numeric_values.nonnegative_int_or_none(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("8", 8),
        (3.9, 3),
        (0, 0),
        (-2, 0),
        (None, 0),
        ("bad", 0),
    ],
)
def test_positive_int_or_zero_clamps_invalid_nonpositive_values(
    value: object,
    expected: int,
) -> None:
    """Retain positive truncating conversion with zero as the malformed-value fallback."""

    assert numeric_values.positive_int_or_zero(value) == expected


@pytest.mark.parametrize(
    ("count", "total", "expected"),
    [(3, 8, 37.5), (1, 3, 33.3), (4, 0, 0.0), (4, -2, 0.0)],
)
def test_percentage_or_zero_preserves_guarded_report_rounding(
    count: int,
    total: int,
    expected: float,
) -> None:
    """Keep one-decimal percentages and a numeric zero for empty totals."""

    assert numeric_values.percentage_or_zero(count, total) == expected


def test_source_adapters_use_repository_finite_numeric_owners() -> None:
    """Keep conversion policy local and finite/integral mechanics in the neutral owner."""

    assert numeric_values.__all__ == [
        "exact_int",
        "finite_float",
        "finite_number",
        "int_or_default",
        "nonnegative_int_or_none",
        "percentage_or_zero",
        "positive_int_or_zero",
        "positive_int_or_none",
    ]
    assert find_spec("sensors.dashboard.numeric_values") is None
    assert find_spec("ingestion.value_helpers") is None
    assert not hasattr(block_gdd, "_finite")
    assert not hasattr(block_gdd_telemetry, "_finite_value")
    assert not hasattr(ksts_daily_summary_gaps, "_finite_temperature")
    assert fleet_backfill_packets._exact_int is numeric_values.exact_int
    assert fleet_backfill_serialization._exact_int is numeric_values.exact_int
    assert influx_history._exact_int is numeric_values.exact_int
    assert influx_history._finite_float is numeric_values.finite_float
    for consumer in (
        altitude_summaries,
        i360_embedded_metadata,
        sorter_set_reuse_refresh_policy,
    ):
        assert consumer._int_or_default is numeric_values.int_or_default
    assert not hasattr(altitude_summaries, "_int_value")
    assert not hasattr(i360_embedded_metadata, "_int_value")
    assert not hasattr(sorter_set_reuse_refresh_policy, "_record_gps_assignment_version")
    for consumer in (
        archive_payloads,
        purpleair_api_telemetry,
        purpleair_telemetry,
        weather_gov_telemetry,
    ):
        assert consumer._finite_number is numeric_values.finite_number
    assert not hasattr(purpleair_telemetry_values, "finite_number")
    assert not hasattr(indexer_artifact_arguments, "positive_int_or_none")
    assert not hasattr(dagster_report_writers, "positive_int_or_none")
    for consumer in (
        index_papers,
        indexer_cli_runner,
        dagster_asset_payloads,
        dagster_production_payloads,
        dagster_sorted_registration,
    ):
        assert consumer._positive_int_or_none is numeric_values.positive_int_or_none


def test_map_count_consumers_use_repository_numeric_owners() -> None:
    """Keep report policy local after retiring the map-specific scalar facade."""

    for consumer, attribute in (
        (direct_odm_batch_profiles, "_nonnegative_int"),
        (sorted_media_tag_mismatch_rows, "_parse_positive_int"),
        (sorted_media_tag_mismatch_values, "_positive_int"),
        (sorted_split_media_assignment, "_positive_int"),
    ):
        assert getattr(consumer, attribute) is numeric_values.nonnegative_int_or_none
    for consumer in (
        filename_metadata,
        review_table_split_rows,
        spatial_best_fit,
        split_candidate_policy,
        split_candidate_sections,
        split_candidates,
    ):
        assert consumer._positive_int is numeric_values.positive_int_or_zero
    for consumer in (spatial_best_fit, split_candidate_sections, split_candidates):
        assert consumer._percent is numeric_values.percentage_or_zero
    assert (
        sorted_media_tag_mismatch_values._percentage_or_zero
        is numeric_values.percentage_or_zero
    )
    assert "_positive_int" not in sorted_split_candidate_plan.__dict__
