"""Define shared embedded-GPS result contracts and report metadata summaries.

Local ExifTool process execution lives in ``gps_evidence.embedded_local``; S3 loaders and
sorted/unsorted orchestration import the shared types and pure normalization helpers here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, cast

from ingestion.gps.altitude_samples import (
    coerce_altitude_samples as _coerce_altitude_samples,
)
from ingestion.media.gps_evidence.summary import gps_file_summary as _gps_file_summary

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
    Mapping[str, EmbeddedGpsResult],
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
    samples = result.get("gps_samples")
    if isinstance(samples, list):
        normalized["gps_samples"] = [
            {"timestamp": sample["timestamp"], "point": list(points[0])}
            for sample in samples
            if isinstance(sample, Mapping) and isinstance(sample.get("timestamp"), str)
            for points in [_coerce_gps_points([sample.get("point")])]
            if points
        ]
    try:
        duration = float(cast(Any, result.get("duration_seconds")))
    except (TypeError, ValueError):
        duration = -1.0
    if duration >= 0:
        normalized["duration_seconds"] = round(duration, 3)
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

    summary = _gps_file_summary(
        points,
        parsed=parsed,
        reason=reason,
        altitude_samples=altitude_samples,
    )
    if points:
        summary["points"] = [list(point) for point in points]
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
