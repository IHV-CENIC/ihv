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
    altitude_summary_from_samples as _altitude_summary_from_samples,
)

VIDEO_EXTENSIONS = frozenset({".avi", ".insv", ".lrf", ".lrv", ".m4v", ".mkv", ".mov", ".mp4"})
EXPANDED_VIDEO_GPS_EXTENSIONS = frozenset({".insv"})
EMBEDDED_GPS_MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | frozenset(
    {
        ".arw",
        ".dng",
        ".heic",
        ".heif",
        ".hif",
        ".jpeg",
        ".jpg",
        ".tif",
        ".tiff",
    }
)

EmbeddedGpsResult = Mapping[str, Any]
EmbeddedGpsLoader = Callable[[str, str, str | None, int], EmbeddedGpsResult]
EmbeddedGpsBatchLoader = Callable[
    [str, Sequence[str], str | None, int],
    dict[str, EmbeddedGpsResult],
]


def normalize_embedded_gps_result(result: EmbeddedGpsResult | None) -> dict[str, Any]:
    """Normalize one metadata loader result into the canonical report shape.

    Args:
        result: Metadata mapping containing points and optional altitude samples, or ``None``.

    Returns:
        Mapping with validated ``points`` and ``altitude_samples`` lists. Missing or invalid
        values are represented by empty lists.
    """

    if result is None:
        return {"points": [], "altitude_samples": []}
    if not isinstance(result, Mapping):
        raise TypeError("embedded GPS loader results must be metadata mappings")
    normalized = {
        "points": _coerce_gps_points(result.get("points") or []),
        "altitude_samples": _coerce_altitude_samples(result.get("altitude_samples") or []),
    }
    for field in (
        "camera_make",
        "camera_model",
        "capture_datetime",
        "capture_datetime_source",
    ):
        value = result.get(field)
        if isinstance(value, str) and value.strip():
            normalized[field] = value.strip()
    return normalized


def embedded_gps_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitude_samples: Sequence[Any] = (),
) -> dict[str, Any]:
    """Serialize embedded-GPS extraction metadata for one media object.

    Args:
        points: Valid ``(longitude, latitude)`` points in source order.
        parsed: Whether the source was successfully inspected.
        reason: Optional explanation for skipped or empty extraction.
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
    summary.update(_altitude_summary_from_samples(altitude_samples))
    if reason is not None:
        summary["reason"] = reason
    return summary


def _coerce_gps_points(points: Any) -> list[tuple[float, float]]:
    """Return valid ``(lon, lat)`` pairs from untrusted metadata values."""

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
