"""Decode Weather.gov observation-page payloads into timestamped source rows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ObservationPage:
    """One validated Weather.gov observation page.

    Attributes:
        observations: Timestamped observation property dictionaries in source order.
        next_url: Absolute next-page URL when pagination continues.
    """

    observations: list[dict[str, Any]]
    next_url: str | None


def decode_observation_page(payload: object) -> ObservationPage:
    """Validate and normalize one Weather.gov observation-page payload.

    Args:
        payload: Decoded response returned by the Weather.gov observations endpoint.

    Returns:
        Timestamped property dictionaries and the optional non-empty next-page URL.

    Raises:
        ValueError: If the response is not an object or its ``features`` field is not a list.
    """

    if not isinstance(payload, dict):
        raise ValueError("Weather.gov observations response is not an object")
    features = payload.get("features", [])
    if not isinstance(features, list):
        raise ValueError("Weather.gov observations response has no feature list")

    observations: list[dict[str, Any]] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        properties = feature.get("properties")
        if not isinstance(properties, dict):
            continue
        timestamp = properties.get("timestamp")
        if isinstance(timestamp, str) and timestamp:
            observations.append(properties)

    pagination = payload.get("pagination")
    next_url = pagination.get("next") if isinstance(pagination, dict) else None
    return ObservationPage(
        observations=observations,
        next_url=next_url if isinstance(next_url, str) and next_url else None,
    )


__all__ = ["ObservationPage", "decode_observation_page"]
