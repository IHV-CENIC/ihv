"""Load GPS points and serialize metadata summaries for unsorted-intake sidecars.

Format-specific altitude parsing is owned by ``unsorted_intake_sidecar_altitude``;
this module keeps the sidecar loader contract, point parsing, bounded point sampling,
and report-facing summary shape together.
"""

from __future__ import annotations

import re
from typing import Any

from map.ingestion.altitude_samples import (
    AltitudeSample,
    altitude_sample,
)
from map.ingestion.altitude_summaries import (
    altitude_summary_from_samples,
)
from map.ingestion.metadata_report_files import SidecarLoader
from map.ingestion.unsorted_intake_sidecar_altitude import (
    parse_sidecar_altitude_samples_text,
)
from scripts.ihv_sorter.gps_parsing import (
    coerce_gps_point,
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)
from scripts.ihv_sorter.gps_sampling import sample_gps_points

MRK_LAT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lat\b", re.IGNORECASE)
MRK_LON_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lon\b", re.IGNORECASE)
GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}
PARSEABLE_GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".srt"}
MAX_SERIALIZED_GPS_POINTS = 500


def sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    """Load and summarize GPS hints from a supported text sidecar object.

    Args:
        bucket: S3 bucket that owns the sidecar object.
        key: Object key for the sidecar file.
        extension: Lowercase sidecar extension, including the leading dot.
        endpoint_url: Optional S3 endpoint passed through to the loader.
        max_sidecar_bytes: Maximum sidecar byte count the loader may read.
        parse_sidecar_content: Whether content parsing is enabled for this report run.
        sidecar_loader: Callable that returns sidecar text or ``None`` when the object should
            not be loaded.

    Returns:
        Serialized sidecar GPS metadata with parse status, point counts, optional sampled
        points, and altitude summary fields when present.
    """

    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in PARSEABLE_GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported GPS sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    altitude_samples = parse_sidecar_altitude_samples_text(text, extension)
    metadata = build_sidecar_gps_summary(
        points,
        parsed=True,
        reason=None,
        altitude_samples=altitude_samples,
    )
    if points:
        metadata["points"] = [
            list(point) for point in sample_gps_points(points, MAX_SERIALIZED_GPS_POINTS)
        ]
    return metadata


def parse_sidecar_gps_points_text(
    text: str,
    extension: str,
) -> list[tuple[float, float]]:
    """Parse GPS points from supported sidecar text into ``(lon, lat)`` pairs.

    Args:
        text: Sidecar content to inspect.
        extension: Lowercase or mixed-case extension, including the leading dot.

    Returns:
        Valid GPS points in source order. Unsupported extensions return an empty list.
    """
    extension = extension.lower()
    if extension == ".csv":
        return parse_csv_points_text(text)
    if extension == ".gpx":
        return parse_gpx_points_text(text)
    if extension == ".srt":
        return parse_labeled_or_pair_points(text)
    if extension == ".mrk":
        return parse_mrk_points_text(text)
    return []


def parse_mrk_points_text(text: str) -> list[tuple[float, float]]:
    """Parse DJI MRK timestamp lines into ``(lon, lat)`` coordinate pairs.

    Args:
        text: MRK sidecar content.

    Returns:
        Valid coordinate pairs in source order.
    """

    points: list[tuple[float, float]] = []
    for line in text.splitlines():
        lat_match = MRK_LAT_RE.search(line)
        lon_match = MRK_LON_RE.search(line)
        if not lat_match or not lon_match:
            continue
        point = coerce_gps_point(lon_match.group(1), lat_match.group(1))
        if point is not None:
            points.append(point)
    return points


def build_sidecar_gps_summary(
    points: list[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None,
    altitudes: list[float] | None = None,
    altitude_samples: list[AltitudeSample] | None = None,
) -> dict[str, Any]:
    """Serialize summary metadata for a parsed sidecar GPS payload.

    Args:
        points: GPS points in ``(lon, lat)`` order.
        parsed: Whether the sidecar content was successfully parsed.
        reason: Optional status reason for an unparsed or partially parsed payload.
        altitudes: Legacy value-only altitude input used when samples are unavailable.
        altitude_samples: Parsed altitude samples with source and reference metadata.

    Returns:
        Report-facing summary fields including point counts, endpoints, and altitude data.
    """
    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if altitude_samples is not None:
        summary.update(altitude_summary_from_samples(altitude_samples))
    else:
        summary.update(
            altitude_summary_from_samples(
                [altitude_sample(value) for value in altitudes or []]
            )
        )
    if reason is not None:
        summary["reason"] = reason
    return summary
