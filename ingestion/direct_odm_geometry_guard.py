"""Check capture-relative ODM point-cloud geometry before meshing.

The job builder embeds this self-contained module in the pinned ODM container. It reads the
cached source GPS metadata and PDAL's summary of the filtered cloud, then writes a review
record into the ODM workspace. No image or point is removed by this check.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, TypeGuard


HORIZONTAL_MIN_LIMIT_M = 2_000.0
HORIZONTAL_GPS_MULTIPLIER = 10.0
VERTICAL_MIN_LIMIT_M = 500.0
VERTICAL_GPS_MULTIPLIER = 5.0


class GeometryGuardError(ValueError):
    """The filtered cloud has an invalid or extreme extent."""


def _limits(gps_span: tuple[float, float], altitude_span: float) -> tuple[float, float]:
    """Return conservative horizontal and vertical limits in metres."""

    return (
        max(HORIZONTAL_MIN_LIMIT_M, HORIZONTAL_GPS_MULTIPLIER * max(gps_span)),
        max(VERTICAL_MIN_LIMIT_M, VERTICAL_GPS_MULTIPLIER * altitude_span),
    )


def _write_decision(path: Path, record: dict[str, Any]) -> None:
    """Write one complete or blocked geometry decision to the workspace."""

    path.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _finite_number(value: object) -> TypeGuard[int | float]:
    """Accept a finite JSON number but not a Boolean."""

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def check_geometry(
    gps_span: tuple[float, float],
    altitude_span: float,
    cloud_span: tuple[float, float, float],
) -> None:
    """Reject cloud spans far beyond the source GPS span.

    Args:
        gps_span: East and north spans of all selected source GPS positions, in metres.
        altitude_span: Altitude span of the same source images, in metres.
        cloud_span: X, Y, and Z spans of the filtered point cloud, in metres.

    Raises:
        GeometryGuardError: A span is invalid or exceeds the conservative limit.
    """

    values = (*gps_span, altitude_span, *cloud_span)
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise GeometryGuardError("invalid source GPS or cloud span")
    horizontal_limit, vertical_limit = _limits(gps_span, altitude_span)
    if max(cloud_span[:2]) > horizontal_limit:
        raise GeometryGuardError(
            f"horizontal cloud span {max(cloud_span[:2]):.1f} m exceeds "
            f"capture-relative limit {horizontal_limit:.1f} m"
        )
    if cloud_span[2] > vertical_limit:
        raise GeometryGuardError(
            f"vertical cloud span {cloud_span[2]:.1f} m exceeds "
            f"capture-relative limit {vertical_limit:.1f} m"
        )


def _source_spans(images: Any) -> tuple[tuple[float, float], float, int]:
    """Read complete source GPS spans from ODM's cached image database."""

    if not isinstance(images, list) or len(images) < 3:
        raise GeometryGuardError("geometry guard requires at least three source images")
    positions: list[tuple[float, float, float]] = []
    for image in images:
        if not isinstance(image, dict):
            raise GeometryGuardError("invalid ODM image record")
        latitude: object = image.get("latitude")
        longitude: object = image.get("longitude")
        altitude: object = image.get("altitude")
        if not (
            _finite_number(latitude) and _finite_number(longitude) and _finite_number(altitude)
        ):
            raise GeometryGuardError("geometry guard requires GPS on every source image")
        positions.append((float(latitude), float(longitude), float(altitude)))
    latitudes = [point[0] for point in positions]
    longitudes = [point[1] for point in positions]
    altitudes = [point[2] for point in positions]
    latitude_center = sum(latitudes) / len(latitudes)
    east_span = (
        (max(longitudes) - min(longitudes)) * 111_320 * math.cos(math.radians(latitude_center))
    )
    north_span = (max(latitudes) - min(latitudes)) * 111_320
    altitude_span = max(altitudes) - min(altitudes)
    return (east_span, north_span), altitude_span, len(positions)


def _cloud_spans(summary: Any) -> tuple[float, float, float]:
    """Read metric bounds from PDAL's filtered PLY summary."""

    try:
        bounds = summary["summary"]["bounds"]
        spans = tuple(
            float(bounds[f"max{axis}"]) - float(bounds[f"min{axis}"])
            for axis in ("x", "y", "z")
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GeometryGuardError("PDAL did not return filtered cloud bounds") from exc
    return spans[0], spans[1], spans[2]


def guard_project(project: Path) -> dict[str, Any]:
    """Check one filtered ODM workspace and write its geometry decision.

    Args:
        project: ODM workspace after `odm_filterpoints` and before `odm_meshing`.

    Returns:
        The recorded geometry decision.

    Raises:
        GeometryGuardError: The cloud exceeds a limit or source evidence is incomplete.
        OSError: A required workspace file or the PDAL executable is unavailable.
        subprocess.CalledProcessError: PDAL cannot summarize the filtered cloud.
    """

    evidence_path = project / "odm_geometry_guard.json"
    evidence_path.unlink(missing_ok=True)
    images = json.loads((project / "images.json").read_text(encoding="utf-8"))
    gps_span, altitude_span, image_count = _source_spans(images)
    cloud_path = project / "odm_filterpoints" / "point_cloud.ply"
    result = subprocess.run(
        ["pdal", "info", "--summary", str(cloud_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    cloud_span = _cloud_spans(json.loads(result.stdout))
    horizontal_limit, vertical_limit = _limits(gps_span, altitude_span)
    record: dict[str, Any] = {
        "schema_version": 1,
        "source_image_count": image_count,
        "source_gps_span_m": list(gps_span),
        "source_altitude_span_m": altitude_span,
        "filtered_cloud_span_m": list(cloud_span),
        "horizontal_limit_m": horizontal_limit,
        "vertical_limit_m": vertical_limit,
    }
    try:
        check_geometry(gps_span, altitude_span, cloud_span)
    except GeometryGuardError as exc:
        record.update({"status": "blocked", "reason": str(exc)})
        _write_decision(evidence_path, record)
        raise
    record["status"] = "passed"
    _write_decision(evidence_path, record)
    return record


if __name__ == "__main__":
    workspace = Path(sys.argv[1])
    try:
        decision = guard_project(workspace)
    except (GeometryGuardError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        evidence_path = workspace / "odm_geometry_guard.json"
        if not evidence_path.exists():
            _write_decision(
                evidence_path,
                {"schema_version": 1, "status": "blocked", "reason": str(exc)},
            )
        print(f"ODM geometry guard: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(decision, sort_keys=True))
