"""Calculate unit-selected great-circle distances for repository geographic workflows."""

from __future__ import annotations

import math
from typing import Literal


HaversineDistanceUnit = Literal["m", "km"]

_EARTH_RADIUS_BY_UNIT: dict[HaversineDistanceUnit, float] = {
    "m": 6_371_000.0,
    "km": 6_371.0088,
}


def haversine_distance(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
    *,
    unit: HaversineDistanceUnit,
) -> float:
    """Return the great-circle distance between two WGS84 points.

    The unit selects the exact Earth-radius convention retained from the repository's former
    sorter and Weather.gov implementations: ``6,371,000 m`` or ``6,371.0088 km``.

    Args:
        latitude_a: First point latitude in decimal degrees.
        longitude_a: First point longitude in decimal degrees.
        latitude_b: Second point latitude in decimal degrees.
        longitude_b: Second point longitude in decimal degrees.
        unit: Result unit and matching Earth-radius convention.

    Returns:
        Great-circle distance in metres for ``"m"`` or kilometres for ``"km"``.
    """

    latitude_delta = math.radians(latitude_b - latitude_a)
    longitude_delta = math.radians(longitude_b - longitude_a)
    latitude_a_rad = math.radians(latitude_a)
    latitude_b_rad = math.radians(latitude_b)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_a_rad)
        * math.cos(latitude_b_rad)
        * math.sin(longitude_delta / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_BY_UNIT[unit] * math.asin(math.sqrt(haversine))


__all__ = ["HaversineDistanceUnit", "haversine_distance"]
