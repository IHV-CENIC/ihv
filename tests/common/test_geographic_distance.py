"""Regression coverage for the shared repository geographic-distance owner."""

from __future__ import annotations

import pytest

from common.values import geographic_distance


def test_haversine_distance_preserves_meter_and_kilometer_radius_contracts() -> None:
    """Retain both former Earth-radius conventions behind explicit unit selection."""

    meter_distance = geographic_distance.haversine_distance(
        38.5,
        -122.4,
        38.5,
        -121.9,
        unit="m",
    )
    kilometer_distance = geographic_distance.haversine_distance(
        38.5,
        -122.4,
        38.5,
        -121.9,
        unit="km",
    )

    assert meter_distance == pytest.approx(43_510.97479261474)
    assert kilometer_distance == pytest.approx(43.51103489253283)


def test_haversine_distance_is_zero_and_symmetric() -> None:
    """Preserve the shared great-circle invariants for WGS84 point pairs."""

    assert geographic_distance.haversine_distance(
        38.5,
        -122.4,
        38.5,
        -122.4,
        unit="m",
    ) == pytest.approx(0.0)
    forward = geographic_distance.haversine_distance(
        38.5,
        -122.4,
        38.6,
        -122.3,
        unit="m",
    )
    reverse = geographic_distance.haversine_distance(
        38.6,
        -122.3,
        38.5,
        -122.4,
        unit="m",
    )

    assert forward == pytest.approx(reverse, rel=1e-12)
    assert geographic_distance.__all__ == [
        "HaversineDistanceUnit",
        "haversine_distance",
    ]
