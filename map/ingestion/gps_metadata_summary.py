"""Build file- and set-level GPS metadata summaries for ingestion records."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from map.ingestion.altitude_summaries import (
    aggregate_altitude_summaries,
    altitude_summary_from_samples,
)


@dataclass(frozen=True)
class _GpsEvidenceKind:
    """Describe one set-level GPS evidence source and its summary key names.

    Attributes:
        metadata_key: File-record key holding this source's parsed GPS metadata.
        altitude_source: Source label passed to altitude aggregation.
        file_count_key: Summary key counting files carrying this evidence.
        parsed_file_count_key: Summary key counting files whose evidence parsed.
    """

    metadata_key: str
    altitude_source: str
    file_count_key: str
    parsed_file_count_key: str


_SIDECAR_GPS = _GpsEvidenceKind(
    metadata_key="sidecar_gps_metadata",
    altitude_source="sidecar_gps",
    file_count_key="sidecar_file_count",
    parsed_file_count_key="parsed_sidecar_file_count",
)
_EMBEDDED_GPS = _GpsEvidenceKind(
    metadata_key="embedded_gps_metadata",
    altitude_source="embedded_gps",
    file_count_key="media_file_count",
    parsed_file_count_key="parsed_media_file_count",
)


def gps_file_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitude_samples: Sequence[Any] = (),
) -> dict[str, Any]:
    """Build source-neutral GPS state for one ingested file.

    Point-list serialization remains with the embedded and sidecar owners because embedded
    extraction retains its complete bounded result while sidecars apply a separate sampling
    policy. This function owns the common status, endpoint, and altitude-provenance fields.

    Args:
        points: Valid ``(longitude, latitude)`` points in source order.
        parsed: Whether the source was successfully inspected.
        reason: Optional explanation for skipped or empty extraction.
        altitude_samples: Tagged altitude samples with reference metadata.

    Returns:
        Report-facing status, point count/endpoints, optional reason, and altitude summary.
    """

    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    summary.update(altitude_summary_from_samples(altitude_samples))
    if reason is not None:
        summary["reason"] = reason
    return summary


def sidecar_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate sidecar GPS parsing results across one grouped media set."""

    return _gps_summary(files, _SIDECAR_GPS)


def sidecar_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from file-level sidecar metadata."""

    return _gps_points_from_metadata(files, _SIDECAR_GPS.metadata_key)


def embedded_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate embedded media GPS extraction results across one grouped media set."""

    return _gps_summary(files, _EMBEDDED_GPS)


def embedded_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from embedded media metadata."""

    return _gps_points_from_metadata(files, _EMBEDDED_GPS.metadata_key)


def set_altitude_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate preferred set-level altitude evidence from sidecars or media."""

    summary: dict[str, Any] = {}
    for kind in (_SIDECAR_GPS, _EMBEDDED_GPS):
        summary = aggregate_altitude_summaries(
            _gps_records(files, kind.metadata_key),
            altitude_source=kind.altitude_source,
        )
        if summary:
            break
    return summary


def _gps_summary(
    files: Sequence[Mapping[str, Any]],
    kind: _GpsEvidenceKind,
) -> dict[str, Any]:
    """Aggregate one GPS evidence source across a grouped media set.

    Args:
        files: File records belonging to one grouped media set.
        kind: Evidence source whose metadata key and summary key names apply.

    Returns:
        Set-level counts, bounding points, and altitude evidence for that source.
    """

    gps_records = _gps_records(files, kind.metadata_key)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    summary = {
        kind.file_count_key: len(gps_records),
        kind.parsed_file_count_key: len(parsed_records),
        "point_count": sum(int(item.get("point_count") or 0) for item in gps_records),
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }
    altitude = aggregate_altitude_summaries(
        gps_records,
        altitude_source=kind.altitude_source,
    )
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    for field, summary_key in (
        ("camera_make", "camera_makes"),
        ("camera_model", "camera_models"),
        ("capture_datetime", "capture_datetimes"),
        ("capture_datetime_source", "capture_datetime_sources"),
    ):
        values = sorted(
            {
                str(item[field])
                for item in gps_records
                if isinstance(item.get(field), str) and str(item[field]).strip()
            }
        )
        if values:
            summary[summary_key] = values
    return summary


def _gps_records(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[Mapping[str, Any]]:
    """Collect object-shaped GPS metadata for one source across file records.

    Args:
        files: File records belonging to one grouped media set.
        metadata_key: File-record key holding the source's parsed GPS metadata.

    Returns:
        The present metadata mappings in file order.
    """

    return [
        item[metadata_key] for item in files if isinstance(item.get(metadata_key), Mapping)
    ]


def _gps_points_from_metadata(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[tuple[float, float]]:
    """Collect parsed GPS point samples from one metadata key across file records."""

    points: list[tuple[float, float]] = []
    for metadata in _gps_records(files, metadata_key):
        for point in metadata.get("points", []):
            if not isinstance(point, Sequence) or len(point) != 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points


__all__ = [
    "embedded_gps_points",
    "embedded_gps_summary",
    "gps_file_summary",
    "set_altitude_summary",
    "sidecar_gps_points",
    "sidecar_gps_summary",
]
