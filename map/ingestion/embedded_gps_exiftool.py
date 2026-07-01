"""ExifTool output parsers for embedded GPS media metadata."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.altitude_metadata import coerce_altitude_m
from scripts.ihv_sorter.gps_exiftool_parsing import (
    parse_exiftool_latlon_lines,
    parse_insta360_embedded_gps_text as parse_insta360_embedded_gps_text,
)
from scripts.ihv_sorter.gps_parsing import (
    coerce_nonzero_gps_point,
)
from scripts.ihv_sorter.gps_sampling import sample_gps_points


def parse_exiftool_gps_output(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> list[tuple[float, float]]:
    """Parse ``exiftool`` latitude/longitude CSV lines into ``(lon, lat)`` points."""

    return parse_exiftool_latlon_lines(
        output,
        sample_every=sample_every,
        max_points=max_points,
    )


def parse_exiftool_gps_metadata_csv(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> dict[str, dict[str, list[tuple[float, float]] | list[float]]]:
    """Parse ExifTool CSV output into source-file GPS and altitude samples."""

    results: dict[str, dict[str, list[tuple[float, float]] | list[float]]] = {}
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
            result_payload = {"points": [], "altitudes": []}
            results[source] = result_payload
            result_source = source
        row_index = row_counts.get(result_source, 0)
        row_counts[result_source] = row_index + 1
        if sample_every > 1 and row_index % sample_every != 0:
            continue
        altitude = _row_altitude(row)
        if altitude is not None:
            result_payload.setdefault("altitudes", []).append(altitude)
        points = result_payload.setdefault("points", [])
        point = _row_gps_point(row)
        if point is not None:
            points.append(point)
    for result_payload in results.values():
        points = result_payload.get("points")
        if isinstance(points, list):
            result_payload["points"] = sample_gps_points(points, max_points)


def _row_gps_point(row: Mapping[str, Any]) -> tuple[float, float] | None:
    """Return one valid ``(lon, lat)`` point from an ExifTool CSV row."""

    return coerce_nonzero_gps_point(row.get("GPSLongitude"), row.get("GPSLatitude"))


def _row_altitude(row: Mapping[str, Any]) -> float | None:
    """Return the preferred altitude from an ExifTool CSV row."""

    for key in ("RelativeAltitude", "GPSAltitude", "AbsoluteAltitude"):
        altitude = coerce_altitude_m(row.get(key))
        if altitude is not None:
            return altitude
    return None
