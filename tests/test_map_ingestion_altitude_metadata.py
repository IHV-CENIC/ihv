"""Tests for altitude metadata aggregation helpers."""

from __future__ import annotations

from map.ingestion.altitude_metadata import (
    aggregate_altitude_summaries,
    altitude_sample,
    altitude_summary_from_samples,
    has_only_altitude_reference,
    has_only_relative_altitude_reference,
)


def test_aggregate_altitude_summaries_preserves_zero_values() -> None:
    """Zero meter altitude samples are valid values, not missing fields."""

    assert aggregate_altitude_summaries(
        [
            {
                "altitude_count": 2,
                "average_altitude_m": 10.0,
                "first_altitude_m": 20.0,
                "last_altitude_m": 0.0,
                "max_altitude_m": 20.0,
                "min_altitude_m": 0.0,
            }
        ],
        altitude_source="sidecar_gps",
    ) == {
        "altitude_count": 2,
        "altitude_source": "sidecar_gps",
        "average_altitude_m": 10.0,
        "first_altitude_m": 20.0,
        "last_altitude_m": 0.0,
        "max_altitude_m": 20.0,
        "min_altitude_m": 0.0,
    }


def test_altitude_summary_preserves_selected_tag_reference_counts() -> None:
    """Altitude provenance should survive file and set-level aggregation."""

    file_summary = altitude_summary_from_samples(
        [
            altitude_sample(31.2, tag="rel_alt"),
            altitude_sample(31.4, tag="rel_alt"),
        ]
    )

    assert file_summary == {
        "altitude_count": 2,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 2},
        "altitude_tag_counts": {"rel_alt": 2},
        "average_altitude_m": 31.3,
        "first_altitude_m": 31.2,
        "last_altitude_m": 31.4,
        "max_altitude_m": 31.4,
        "min_altitude_m": 31.2,
    }
    assert has_only_relative_altitude_reference(file_summary)
    assert has_only_altitude_reference(file_summary, "relative")
    assert not has_only_relative_altitude_reference(
        {
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 2},
        }
    )
    assert has_only_altitude_reference(
        {
            "altitude_count": 2,
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 2},
        },
        "ellipsoid",
    )
    assert not has_only_relative_altitude_reference(
        {
            "altitude_count": 3,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 2},
        }
    )
