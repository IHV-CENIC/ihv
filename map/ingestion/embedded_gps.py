"""Define shared embedded-GPS result contracts and report metadata summaries.

Local ExifTool process execution lives in ``embedded_gps_local``; S3 loaders and
sorted/unsorted orchestration import the shared types and pure normalization helpers here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from map.ingestion.altitude_samples import (
    coerce_altitude_samples as _coerce_altitude_samples,
)
from map.ingestion.altitude_summaries import (
    altitude_summary as _altitude_summary,
    altitude_summary_from_samples as _altitude_summary_from_samples,
    coerce_altitudes_m as _coerce_altitudes_m,
)

VIDEO_EXTENSIONS = frozenset({".avi", ".insv", ".lrf", ".lrv", ".m4v", ".mkv", ".mov", ".mp4"})
EXPANDED_VIDEO_GPS_EXTENSIONS = frozenset({".insv"})
EMBEDDED_GPS_MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | frozenset(
    {
        ".dng",
        ".jpeg",
        ".jpg",
        ".tif",
        ".tiff",
    }
)

EmbeddedGpsResult = Mapping[str, Any] | Sequence[tuple[float, float]]
EmbeddedGpsLoader = Callable[[str, str, str | None, int], EmbeddedGpsResult]
EmbeddedGpsBatchLoader = Callable[
    [str, Sequence[str], str | None, int],
    dict[str, EmbeddedGpsResult],
]


def normalize_embedded_gps_result(result: EmbeddedGpsResult | None) -> dict[str, Any]:
    """Normalize point-list and rich loader results into one metadata shape.

    Args:
        result: Loader output containing points, optional altitude values, or ``None``.

    Returns:
        Mapping with validated ``points``, ``altitudes``, and ``altitude_samples`` lists.
        Missing or invalid values are represented by empty lists.
    """

    if result is None:
        return {"points": [], "altitudes": [], "altitude_samples": []}
    if isinstance(result, Mapping):
        return {
            "points": _coerce_gps_points(result.get("points") or []),
            "altitudes": _coerce_altitudes_m(result.get("altitudes") or []),
            "altitude_samples": _coerce_altitude_samples(result.get("altitude_samples") or []),
        }
    return {"points": _coerce_gps_points(result), "altitudes": [], "altitude_samples": []}


def embedded_gps_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitudes: Sequence[float] | None = None,
    altitude_samples: Sequence[Any] | None = None,
) -> dict[str, Any]:
    """Serialize embedded-GPS extraction metadata for one media object.

    Args:
        points: Valid ``(longitude, latitude)`` points in source order.
        parsed: Whether the source was successfully inspected.
        reason: Optional explanation for skipped or empty extraction.
        altitudes: Value-only altitude samples used when tagged samples are absent.
        altitude_samples: Tagged altitude samples with reference metadata.

    Returns:
        Report-facing metadata containing point endpoints, optional points, and altitude
        summary fields.
    """

    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if points:
        summary["points"] = [list(point) for point in points]
    if altitude_samples:
        summary.update(_altitude_summary_from_samples(altitude_samples))
    else:
        summary.update(_altitude_summary(altitudes))
    if reason is not None:
        summary["reason"] = reason
    return summary


def _coerce_gps_points(points: Any) -> list[tuple[float, float]]:
    """Return valid ``(lon, lat)`` pairs from a legacy payload."""

    coerced: list[tuple[float, float]] = []
    if not isinstance(points, Sequence) or isinstance(points, (str, bytes)):
        return coerced
    for point in points:
        if not isinstance(point, Sequence) or len(point) < 2:
            continue
        try:
            lon = float(point[0])
            lat = float(point[1])
        except (TypeError, ValueError):
            continue
        if abs(lat) > 90 or abs(lon) > 180:
            continue
        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue
        coerced.append((lon, lat))
    return coerced


def media_supports_embedded_gps(extension: str) -> bool:
    """Return whether a media extension should be sampled for embedded GPS."""

    return extension.lower() in EMBEDDED_GPS_MEDIA_EXTENSIONS


__all__ = [
    "EMBEDDED_GPS_MEDIA_EXTENSIONS",
    "EXPANDED_VIDEO_GPS_EXTENSIONS",
    "EmbeddedGpsBatchLoader",
    "EmbeddedGpsLoader",
    "EmbeddedGpsResult",
    "VIDEO_EXTENSIONS",
    "embedded_gps_summary",
    "media_supports_embedded_gps",
    "normalize_embedded_gps_result",
]
