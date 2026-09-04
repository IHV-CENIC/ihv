"""ExifTool output parsers for embedded GPS media metadata."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from pathlib import Path
import re
from typing import Any

from map.ingestion.altitude_samples import (
    AltitudeSample as _AltitudeSample,
    altitude_reference_for_tag as _altitude_reference_for_tag,
    altitude_sample as _altitude_sample,
)
from scripts.ihv_sorter.gps_coordinates import (
    coerce_nonzero_gps_point as _coerce_nonzero_gps_point,
)
from scripts.ihv_sorter.gps_sampling import sample_gps_points as _sample_gps_points


def parse_exiftool_gps_metadata_csv(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> dict[str, dict[str, Any]]:
    """Parse ExifTool CSV output into source-file GPS and altitude samples."""

    results: dict[str, dict[str, list[tuple[float, float]] | list[_AltitudeSample]]] = {}
    update_exiftool_gps_metadata_results(
        output,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    return results


def update_exiftool_gps_metadata_results(
    output: str,
    results: dict[str, dict[str, Any]],
    *,
    sample_every: int,
    max_points: int,
) -> None:
    """Parse ExifTool CSV output into existing path-keyed metadata payloads."""

    row_counts: dict[str, int] = {}
    path_keys = {str(Path(path)): path for path in results}
    for row in csv.DictReader(output.splitlines()):
        source = row.get("SourceFile") or ""
        result_source = source
        result_payload = results.get(source)
        if result_payload is None:
            normalized_source = str(Path(source)) if source else ""
            result_payload = results.get(normalized_source)
            result_source = path_keys.get(normalized_source, source)
        if result_payload is None:
            if not source:
                continue
            result_payload = {"points": [], "altitude_samples": []}
            results[source] = result_payload
            result_source = source
        row_index = row_counts.get(result_source, 0)
        row_counts[result_source] = row_index + 1
        if sample_every > 1 and row_index % sample_every != 0:
            continue
        altitude = _row_altitude_sample(row)
        if altitude is not None:
            result_payload.setdefault("altitude_samples", []).append(altitude)
        _update_capture_metadata(result_payload, row)
        points = result_payload.setdefault("points", [])
        point = _row_gps_point(row)
        if point is not None:
            points.append(point)
    for result_payload in results.values():
        points = result_payload.get("points")
        if isinstance(points, list):
            result_payload["points"] = _sample_gps_points(points, max_points)


def _row_gps_point(row: Mapping[str, Any]) -> tuple[float, float] | None:
    """Return one valid ``(lon, lat)`` point from an ExifTool CSV row."""

    return _coerce_nonzero_gps_point(row.get("GPSLongitude"), row.get("GPSLatitude"))


def _row_altitude_sample(row: Mapping[str, Any]) -> _AltitudeSample | None:
    """Return the preferred altitude sample from an ExifTool CSV row."""

    for key in ("RelativeAltitude", "GPSAltitude", "AbsoluteAltitude"):
        sample = _altitude_sample(
            row.get(key),
            tag=key,
            reference=_altitude_reference_for_tag(key),
        )
        if sample is not None:
            return sample
    return None


def _update_capture_metadata(
    result_payload: dict[str, Any],
    row: Mapping[str, Any],
) -> None:
    """Attach stable camera and capture-time fields from one ExifTool row."""

    if "capture_datetime" not in result_payload:
        for tag in ("DateTimeOriginal", "CreateDate"):
            capture_datetime = _normalized_exif_datetime(row.get(tag))
            if capture_datetime is not None:
                result_payload["capture_datetime"] = capture_datetime
                result_payload["capture_datetime_source"] = tag
                break
    for source_key, target_key in (("Make", "camera_make"), ("Model", "camera_model")):
        value = row.get(source_key)
        if target_key not in result_payload and isinstance(value, str) and value.strip():
            result_payload[target_key] = value.strip()
    if "duration_seconds" not in result_payload:
        duration = _duration_seconds(row.get("Duration"))
        if duration is not None:
            result_payload["duration_seconds"] = duration


def _duration_seconds(value: Any) -> float | None:
    """Return a non-negative numeric ExifTool duration."""

    try:
        duration = float(value)
    except (TypeError, ValueError):
        return None
    return round(duration, 3) if duration >= 0 else None


_EXIF_DATETIME_RE = re.compile(
    r"^(?P<year>\d{4}):(?P<month>\d{2}):(?P<day>\d{2})[ T]"
    r"(?P<time>\d{2}:\d{2}:\d{2})(?P<suffix>.*)$"
)


def _normalized_exif_datetime(value: Any) -> str | None:
    """Normalize an Exif date-time string to an ISO-like report value."""

    if not isinstance(value, str):
        return None
    match = _EXIF_DATETIME_RE.match(value.strip())
    if match is None:
        return None
    return (
        f"{match.group('year')}-{match.group('month')}-{match.group('day')}T"
        f"{match.group('time')}{match.group('suffix')}"
    )


__all__ = [
    "parse_exiftool_gps_metadata_csv",
    "update_exiftool_gps_metadata_results",
]
