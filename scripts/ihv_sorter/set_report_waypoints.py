"""M3M waypoint helpers for sorter set report records.

This module owns the source-specific waypoint-1 zone policy used when rendering M3M folder
set reports.
"""

from __future__ import annotations

from typing import Any

# Bounding box for the M3M waypoint-1 zone (between H2 and I blocks, ~100 m buffer).
# H2: lon [-122.8984, -122.8972] lat [38.4556, 38.4571]
# I:  lon [-122.9007, -122.8981] lat [38.4538, 38.4559]
# (min_lon, max_lon, min_lat, max_lat)
M3M_WAYPOINT1_ZONE = (-122.902, -122.896, 38.452, 38.458)


def is_in_m3m_waypoint1_zone(lon: float, lat: float) -> bool:
    """Return True when a GPS point falls within the M3M waypoint-1 zone.

    The zone covers the area between and around the H2 and I blocks where the drone is expected
    to capture a photo at waypoint 1 before each M3M survey flight.

    Args:
        lon: Longitude.
        lat: Latitude.

    Returns:
        True when the point falls within the waypoint-1 zone.
    """
    min_lon, max_lon, min_lat, max_lat = M3M_WAYPOINT1_ZONE
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def build_m3m_waypoint_1_record(
    waypoint_1_point: tuple[float, float] | None,
) -> dict[str, bool | None]:
    """Build the structured waypoint-1 payload for an M3M folder set.

    Args:
        waypoint_1_point: First-file GPS point, or ``None`` when no waypoint GPS is available.

    Returns:
        A report payload describing whether waypoint GPS exists and whether it is in-zone.
    """
    if waypoint_1_point is None:
        return {"has_gps": False, "in_zone": None}

    lon, lat = waypoint_1_point
    return {"has_gps": True, "in_zone": is_in_m3m_waypoint1_zone(lon, lat)}


def waypoint_1_is_in_zone(record: dict[str, Any]) -> bool:
    """Return True when a set report record has an in-zone waypoint-1 payload.

    Args:
        record: Structured set report payload.

    Returns:
        True when waypoint-1 GPS exists and falls in the expected zone.
    """
    waypoint_1 = record.get("waypoint_1")
    return (
        isinstance(waypoint_1, dict)
        and bool(waypoint_1.get("has_gps"))
        and bool(waypoint_1.get("in_zone"))
    )
