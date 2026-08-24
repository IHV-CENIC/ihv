"""Build and persist static GeoJSON feature collections for the map frontend."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
import json
from pathlib import Path
from typing import Any


FeatureExtent = tuple[dict[str, Any], Sequence[float]]


def build_feature_collection(
    feature_extents: Iterable[FeatureExtent],
) -> dict[str, Any]:
    """Build one feature collection and its combined two-dimensional extent.

    Args:
        feature_extents: Pairs containing a GeoJSON feature and its
            ``(min_x, min_y, max_x, max_y)`` extent.

    Returns:
        GeoJSON FeatureCollection with features in input order and their combined bbox.

    Raises:
        ValueError: If no feature extents are supplied.
    """

    items = list(feature_extents)
    features = [feature for feature, _extent in items]
    extents = [extent for _feature, extent in items]
    return {
        "type": "FeatureCollection",
        "bbox": [
            min(extent[0] for extent in extents),
            min(extent[1] for extent in extents),
            max(extent[2] for extent in extents),
            max(extent[3] for extent in extents),
        ],
        "features": features,
    }


def write_feature_collection(output: Path, payload: dict[str, Any]) -> None:
    """Write a feature collection as compact, newline-terminated JSON.

    Args:
        output: Destination path whose missing parents should be created.
        payload: GeoJSON FeatureCollection to serialize.
    """

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


__all__ = ["build_feature_collection", "write_feature_collection"]
