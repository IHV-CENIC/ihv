"""Set-level GPS and altitude aggregation for ingestion file records."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.altitude_summaries import aggregate_altitude_summaries


def sidecar_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate sidecar GPS parsing results across one grouped media set."""

    gps_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    summary = {
        "sidecar_file_count": len(gps_records),
        "parsed_sidecar_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }
    altitude = aggregate_altitude_summaries(
        gps_records,
        altitude_source="sidecar_gps",
    )
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    return summary


def sidecar_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from file-level sidecar metadata."""

    return _gps_points_from_metadata(files, "sidecar_gps_metadata")


def embedded_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate embedded media GPS extraction results across one grouped media set."""

    gps_records = [
        item["embedded_gps_metadata"]
        for item in files
        if isinstance(item.get("embedded_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    summary = {
        "media_file_count": len(gps_records),
        "parsed_media_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }
    altitude = aggregate_altitude_summaries(
        gps_records,
        altitude_source="embedded_gps",
    )
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    return summary


def embedded_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from embedded media metadata."""

    return _gps_points_from_metadata(files, "embedded_gps_metadata")


def set_altitude_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate preferred set-level altitude evidence from sidecars or media."""

    sidecar_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    sidecar_summary = aggregate_altitude_summaries(
        sidecar_records,
        altitude_source="sidecar_gps",
    )
    if sidecar_summary:
        return sidecar_summary
    embedded_records = [
        item["embedded_gps_metadata"]
        for item in files
        if isinstance(item.get("embedded_gps_metadata"), Mapping)
    ]
    return aggregate_altitude_summaries(
        embedded_records,
        altitude_source="embedded_gps",
    )


def _gps_points_from_metadata(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[tuple[float, float]]:
    """Collect parsed GPS point samples from one metadata key across file records."""

    points: list[tuple[float, float]] = []
    for item in files:
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        for point in metadata.get("points", []):
            if not isinstance(point, Sequence) or len(point) != 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points
