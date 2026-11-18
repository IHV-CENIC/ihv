"""Shared helpers for canonical latitude/longitude hint parsing."""

from __future__ import annotations

import re
from typing import Any

from common.values.text_values import collapsed_text as _collapsed_text


COORDINATE_PAIR_RE = re.compile(
    r"lat=([-+]?\d+(?:\.\d+)?),\s*lon=([-+]?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def parse_canonical_coordinate_pairs(value: Any) -> list[tuple[float, float]]:
    """Parse canonical ``lat=..., lon=...`` strings into ``(lat, lon)`` pairs."""
    pairs: list[tuple[float, float]] = []
    for lat_text, lon_text in COORDINATE_PAIR_RE.findall(_collapsed_text(value)):
        pairs.append((float(lat_text), float(lon_text)))
    return pairs


def parse_canonical_lon_lat_pairs(value: Any) -> list[tuple[float, float]]:
    """Parse canonical ``lat=..., lon=...`` strings into ``(lon, lat)`` pairs."""
    return [
        (lon_value, lat_value)
        for lat_value, lon_value in parse_canonical_coordinate_pairs(value)
    ]


def parse_first_canonical_coordinate_pair(
    value: Any,
) -> tuple[float, float] | None:
    """Return the first canonical ``lat=..., lon=...`` pair when present."""
    pairs = parse_canonical_coordinate_pairs(value)
    return pairs[0] if pairs else None


def parse_kml_coordinate_points(value: Any) -> list[tuple[float, float]]:
    """Parse KML coordinate text into ``(lon, lat)`` points."""
    points: list[tuple[float, float]] = []
    for token in _collapsed_text(value).split():
        parts = token.split(",")
        if len(parts) < 2:
            continue
        try:
            lon = float(parts[0])
            lat = float(parts[1])
        except ValueError:
            continue
        points.append((lon, lat))
    return points


def parse_first_kml_coordinate_point(value: Any) -> tuple[float, float] | None:
    """Return the first KML ``lon,lat`` point when present."""
    points = parse_kml_coordinate_points(value)
    return points[0] if points else None


def format_decimal(value: float) -> str:
    """Render a float without trailing zero padding."""
    rendered = f"{value:.9f}".rstrip("0").rstrip(".")
    return rendered or "0"


def format_coordinate_pair(*, lat: float, lon: float) -> str:
    """Format latitude and longitude in canonical ``lat=..., lon=...`` form."""
    return f"lat={format_decimal(lat)}, lon={format_decimal(lon)}"
