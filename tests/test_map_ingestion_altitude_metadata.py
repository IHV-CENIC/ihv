"""Tests for altitude metadata aggregation helpers."""

from __future__ import annotations

from map.ingestion.altitude_metadata import aggregate_altitude_summaries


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
