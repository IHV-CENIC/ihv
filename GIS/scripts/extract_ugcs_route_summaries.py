#!/usr/bin/env python3
"""Write per-mission CSV summaries from UgCS route JSON exports."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from GIS.scripts.coordinate_parsing import format_decimal  # noqa: E402
from GIS.scripts.extract_ugcs_route_boundaries import (  # noqa: E402
    COORDINATE_UNITS,
    DEFAULT_ENDPOINT_URL,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SOURCE_S3_URI,
    SourcePayload,
    extract_route_boundaries,
    load_local_sources,
    load_s3_sources,
    safe_path_component,
)
from map.ingestion.spatial_assignment import assign_points_to_block  # noqa: E402
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons  # noqa: E402


CSV_COLUMNS = (
    "source_file",
    "source_uri",
    "mission_name",
    "mission_created_at",
    "route_index",
    "route_name",
    "route_kml",
    "blocks_covered",
    "vehicle_profile",
    "vehicle_type",
    "vehicle_platform_code",
    "safe_altitude_m",
    "max_altitude_m",
    "initial_speed_mps",
    "max_speed_mps",
    "takeoff_height_m",
    "corner_radius_m",
    "trajectory_type",
    "segment_count",
    "waypoint_count",
    "polygon_count",
    "pattern_types",
    "action_types",
    "cameras",
    "altitude_types",
    "route_parameters_json",
    "vehicle_parameters_json",
    "failsafes_json",
    "pattern_parameters_json",
    "waypoints_json",
    "segment_actions_json",
)
ROUTE_PARAMETER_FIELDS = (
    "safeAltitude",
    "maxAltitude",
    "initialSpeed",
    "maxSpeed",
    "takeoffHeight",
    "cornerRadius",
    "trajectoryType",
    "startDelay",
    "scheduledTime",
    "checkAerodromeNfz",
    "checkCustomNfz",
)
VEHICLE_PARAMETER_FIELDS = (
    "height",
    "width",
    "length",
    "maxHorizontalSpeed",
    "maxAltitude",
    "maxAltitudeAgl",
    "maxFlightTime",
    "maxWaypoints",
    "defaultHorizontalSpeed",
    "cornerRadius",
)


def export_route_summaries(
    sources: Sequence[SourcePayload],
    output_dir: Path,
    *,
    block_polygons: BlockPolygons | None = None,
    coordinate_unit: str = "auto",
    csv_name: str = "route-summary.csv",
) -> dict[str, Any]:
    """Write one route-summary CSV beside each source folder's route KML files."""

    output_dir.mkdir(parents=True, exist_ok=True)
    route_sources = [source for source in sources if _has_mission_routes(source)]
    source_summaries: list[dict[str, Any]] = []
    route_count = 0
    for source in sorted(route_sources, key=lambda item: item.name.lower()):
        source_dir_name = safe_path_component(Path(source.name).stem, fallback="source")
        source_dir = output_dir / source_dir_name
        source_dir.mkdir(parents=True, exist_ok=True)
        rows = route_summary_rows(
            source,
            output_dir=output_dir,
            block_polygons=block_polygons,
            coordinate_unit=coordinate_unit,
        )
        csv_path = source_dir / csv_name
        _write_csv(csv_path, rows)
        route_count += len(rows)
        source_summaries.append(
            {
                "source_file": source.name,
                "source_uri": source.uri,
                "output_folder": source_dir_name,
                "csv_file": f"{source_dir_name}/{csv_name}",
                "route_count": len(rows),
            }
        )

    manifest = {
        "source_count": len(route_sources),
        "route_count": route_count,
        "csv_file_count": len(source_summaries),
        "coordinate_unit": coordinate_unit,
        "sources": source_summaries,
    }
    (output_dir / "route-summary-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def _has_mission_routes(source: SourcePayload) -> bool:
    """Return whether a source payload looks like a UgCS mission route export."""

    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return False
    return isinstance(mission.get("routes"), list)


def route_summary_rows(
    source: SourcePayload,
    *,
    output_dir: Path,
    block_polygons: BlockPolygons | None = None,
    coordinate_unit: str = "auto",
) -> list[dict[str, str]]:
    """Return CSV-ready route summary rows for one UgCS source payload."""

    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")
    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return []
    routes = mission.get("routes")
    if not isinstance(routes, list):
        return []

    mission_name = _text(mission.get("name")) or Path(source.name).stem
    route_kml_files = _route_kml_files(source, output_dir, coordinate_unit=coordinate_unit)
    vehicle_profiles = _vehicle_profiles(source.payload.get("vehicleProfiles"))
    rows: list[dict[str, str]] = []
    for route_index, route in enumerate(routes, start=1):
        if not isinstance(route, Mapping):
            continue
        route_name = _text(route.get("name")) or f"Route {route_index}"
        segments = route.get("segments")
        segment_list = (
            [item for item in segments if isinstance(item, Mapping)]
            if isinstance(segments, list)
            else []
        )
        vehicle_profile_name = _text(route.get("vehicleProfile"))
        vehicle_profile = vehicle_profiles.get(vehicle_profile_name, {})
        route_points = _route_points(segment_list, coordinate_unit=coordinate_unit)
        rows.append(
            {
                "source_file": source.name,
                "source_uri": source.uri,
                "mission_name": mission_name,
                "mission_created_at": _timestamp(mission.get("creationTime")),
                "route_index": str(route_index),
                "route_name": route_name,
                "route_kml": route_kml_files.get(route_index, ""),
                "blocks_covered": _blocks_covered(route_points, block_polygons),
                "vehicle_profile": vehicle_profile_name,
                "vehicle_type": _text(vehicle_profile.get("vehicleType")),
                "vehicle_platform_code": _text(vehicle_profile.get("platformCode")),
                "safe_altitude_m": _scalar(route.get("safeAltitude")),
                "max_altitude_m": _scalar(route.get("maxAltitude")),
                "initial_speed_mps": _scalar(route.get("initialSpeed")),
                "max_speed_mps": _scalar(route.get("maxSpeed")),
                "takeoff_height_m": _scalar(route.get("takeoffHeight")),
                "corner_radius_m": _scalar(route.get("cornerRadius")),
                "trajectory_type": _text(route.get("trajectoryType")),
                "segment_count": str(len(segment_list)),
                "waypoint_count": str(_segment_type_counts(segment_list).get("Waypoint", 0)),
                "polygon_count": str(
                    sum(
                        1
                        for item in segment_list
                        if isinstance(item.get("polygon"), Mapping)
                    )
                ),
                "pattern_types": _joined_counts(_pattern_type_counts(segment_list)),
                "action_types": _joined_counts(_action_type_counts(segment_list)),
                "cameras": _joined_unique(_segment_parameter_values(segment_list, "camera")),
                "altitude_types": _joined_unique(_altitude_types(segment_list)),
                "route_parameters_json": _json(
                    _selected_mapping(route, ROUTE_PARAMETER_FIELDS)
                ),
                "vehicle_parameters_json": _json(
                    _selected_mapping(
                        vehicle_profile.get("parameters"),
                        VEHICLE_PARAMETER_FIELDS,
                    )
                ),
                "failsafes_json": _json(route.get("failsafes")),
                "pattern_parameters_json": _json(_pattern_parameters(segment_list)),
                "waypoints_json": _json(
                    _waypoints(segment_list, coordinate_unit=coordinate_unit)
                ),
                "segment_actions_json": _json(_segment_actions(segment_list)),
            }
        )
    return rows


def _route_kml_files(
    source: SourcePayload,
    output_dir: Path,
    *,
    coordinate_unit: str,
) -> dict[int, str]:
    """Return route-index to generated boundary-KML path for polygon-bearing routes."""

    source_dir_name = safe_path_component(Path(source.name).stem, fallback="source")
    routes, _ = extract_route_boundaries(source, coordinate_unit=coordinate_unit)
    used_names: Counter[str] = Counter()
    files: dict[int, str] = {}
    for route in routes:
        base_name = safe_path_component(
            route.route_name,
            fallback=f"route-{route.route_index}",
        )
        used_names[base_name] += 1
        suffix = "" if used_names[base_name] == 1 else f"-{used_names[base_name]}"
        path = output_dir / source_dir_name / f"{base_name}{suffix}.kml"
        files[route.route_index] = path.relative_to(output_dir).as_posix()
    return files


def _vehicle_profiles(value: Any) -> dict[str, Mapping[str, Any]]:
    """Index UgCS vehicle profile payloads by name."""

    if not isinstance(value, list):
        return {}
    return {
        _text(item.get("name")): item
        for item in value
        if isinstance(item, Mapping) and _text(item.get("name"))
    }


def _route_points(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> list[tuple[float, float]]:
    """Collect route waypoint and polygon points in ``(lon, lat)`` order."""

    points: list[tuple[float, float]] = []
    for segment in segments:
        point = _point(segment.get("point"), coordinate_unit=coordinate_unit)
        if point is not None:
            points.append(point)
        polygon = segment.get("polygon")
        if not isinstance(polygon, Mapping):
            continue
        for payload in polygon.get("points") or []:
            point = _point(payload, coordinate_unit=coordinate_unit)
            if point is not None:
                points.append(point)
    return points


def _point(value: Any, *, coordinate_unit: str) -> tuple[float, float] | None:
    """Normalize one UgCS point payload into KML longitude/latitude order."""

    if not isinstance(value, Mapping):
        return None
    lat = _float(value.get("latitude"))
    lon = _float(value.get("longitude"))
    if lat is None or lon is None:
        return None
    if coordinate_unit == "radians" or (
        coordinate_unit == "auto" and abs(lat) <= 1.570796327 and abs(lon) <= 3.141592655
    ):
        lat = lat * 180.0 / 3.141592653589793
        lon = lon * 180.0 / 3.141592653589793
    return lon, lat


def _blocks_covered(
    points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
) -> str:
    """Return route block labels from point-in-polygon evidence."""

    if not points or not block_polygons:
        return ""
    assignment = assign_points_to_block(points, block_polygons)
    counts = assignment.get("block_counts")
    if not isinstance(counts, Mapping):
        return ""
    return "; ".join(str(name) for name in counts if name)


def _segment_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count segment types."""

    return Counter(_text(item.get("type")) or "Unknown" for item in segments)


def _pattern_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count non-waypoint route pattern segment types."""

    return Counter(
        segment_type
        for segment_type, count in _segment_type_counts(segments).items()
        if segment_type != "Waypoint"
        for _ in range(count)
    )


def _action_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count route action types across all segments."""

    return Counter(
        _text(action.get("type")) or "Unknown"
        for segment in segments
        for action in _actions(segment)
    )


def _segment_parameter_values(
    segments: Sequence[Mapping[str, Any]],
    key: str,
) -> list[str]:
    """Return unique non-empty segment parameter values for one key."""

    values: list[str] = []
    for segment in segments:
        parameters = segment.get("parameters")
        if not isinstance(parameters, Mapping):
            continue
        value = _scalar(parameters.get(key))
        if value:
            values.append(value)
    return values


def _altitude_types(segments: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect route altitude type values from points and segment parameters."""

    values: list[str] = []
    for segment in segments:
        point = segment.get("point")
        if isinstance(point, Mapping):
            values.append(_text(point.get("altitudeType")))
        parameters = segment.get("parameters")
        if isinstance(parameters, Mapping):
            values.append(_text(parameters.get("altitudeType")))
        polygon = segment.get("polygon")
        if isinstance(polygon, Mapping):
            for payload in polygon.get("points") or []:
                if isinstance(payload, Mapping):
                    values.append(_text(payload.get("altitudeType")))
    return values


def _pattern_parameters(segments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return parameter payloads for non-waypoint route patterns."""

    payloads: list[dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        segment_type = _text(segment.get("type")) or "Unknown"
        if segment_type == "Waypoint":
            continue
        payloads.append(
            {
                "segment_index": index,
                "type": segment_type,
                "parameters": _clean_mapping(segment.get("parameters")),
            }
        )
    return payloads


def _waypoints(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> list[dict[str, Any]]:
    """Return waypoint point/action payloads for route replication."""

    waypoints: list[dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        point = segment.get("point")
        if not isinstance(point, Mapping):
            continue
        lon_lat = _point(point, coordinate_unit=coordinate_unit)
        if lon_lat is None:
            continue
        waypoints.append(
            {
                "segment_index": index,
                "longitude": _decimal(lon_lat[0]),
                "latitude": _decimal(lon_lat[1]),
                "altitude": _scalar(point.get("altitude")),
                "altitude_type": _text(point.get("altitudeType")),
                "actions": _clean_actions(_actions(segment)),
                "parameters": _clean_mapping(segment.get("parameters")),
            }
        )
    return waypoints


def _segment_actions(segments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return action payloads by segment."""

    return [
        {
            "segment_index": index,
            "type": _text(segment.get("type")) or "Unknown",
            "actions": _clean_actions(_actions(segment)),
        }
        for index, segment in enumerate(segments, start=1)
        if _actions(segment)
    ]


def _actions(segment: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return action mappings for one segment."""

    actions = segment.get("actions")
    if not isinstance(actions, list):
        return []
    return [action for action in actions if isinstance(action, Mapping)]


def _selected_mapping(value: Any, fields: Sequence[str]) -> dict[str, Any]:
    """Return selected scalar fields from a mapping."""

    if not isinstance(value, Mapping):
        return {}
    return {
        field: _clean_value(value.get(field))
        for field in fields
        if value.get(field) is not None
    }


def _clean_mapping(value: Any) -> dict[str, Any]:
    """Return JSON-serializable scalar values from one mapping."""

    if not isinstance(value, Mapping):
        return {}
    return {
        str(key): _clean_value(item)
        for key, item in value.items()
        if item is not None
    }


def _clean_actions(actions: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return compact action payloads."""

    return [_clean_mapping(action) for action in actions]


def _clean_value(value: Any) -> Any:
    """Return a compact JSON-safe scalar value."""

    if isinstance(value, float):
        return _decimal(value)
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def _joined_counts(counts: Mapping[str, int]) -> str:
    """Render counts as ``name:count`` pairs."""

    return "; ".join(f"{name}:{count}" for name, count in sorted(counts.items()))


def _joined_unique(values: Sequence[str]) -> str:
    """Render stable unique values."""

    return "; ".join(sorted({value for value in values if value}))


def _write_csv(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    """Write route summary rows to CSV."""

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _json(value: Any) -> str:
    """Render compact JSON for a CSV cell."""

    if value in ({}, [], None):
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _timestamp(value: Any) -> str:
    """Render a UgCS millisecond epoch value as UTC ISO-8601."""

    number = _float(value)
    if number is None:
        return ""
    return (
        datetime.fromtimestamp(number / 1000, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _scalar(value: Any) -> str:
    """Render a CSV scalar."""

    if value is None:
        return ""
    if isinstance(value, float):
        return _decimal(value)
    return str(value)


def _decimal(value: float) -> str:
    """Render a compact decimal string."""

    return format_decimal(value)


def _float(value: Any) -> float | None:
    """Return a float when possible."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:
    """Return stripped text for CSV cells and matching keys."""

    return str(value).strip() if value is not None else ""


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the route-summary CLI parser."""

    parser = argparse.ArgumentParser(
        description="Write per-mission CSV summaries from UgCS route JSON exports."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--input",
        type=Path,
        help="Local UgCS JSON file or directory of JSON files to read.",
    )
    source.add_argument(
        "--s3-uri",
        help=f"S3 prefix containing UgCS JSON exports, for example {DEFAULT_SOURCE_S3_URI}",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=(
            "Output directory containing per-source KML folders "
            f"(default: {DEFAULT_OUTPUT_DIR})."
        ),
    )
    parser.add_argument(
        "--block-kml-dir",
        type=Path,
        default=Path("GIS/BLOCKS"),
        help="KML directory used to infer blocks covered by route points.",
    )
    parser.add_argument(
        "--endpoint-url",
        default=os.environ.get("S3_ENDPOINT_URL"),
        help=(
            "Optional S3 endpoint URL. For this repo's Nautilus S3, use "
            f"{DEFAULT_ENDPOINT_URL}."
        ),
    )
    parser.add_argument(
        "--aws-cli",
        default=os.environ.get("MAP_AWS_CLI", "aws"),
        help="AWS CLI executable used for --s3-uri input.",
    )
    parser.add_argument(
        "--coordinate-unit",
        choices=COORDINATE_UNITS,
        default="auto",
        help="Input coordinate unit; auto converts radian-looking UgCS values to degrees.",
    )
    parser.add_argument(
        "--csv-name",
        default="route-summary.csv",
        help="CSV filename to write inside each source folder.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the UgCS route-summary CLI."""

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    sources = (
        load_local_sources(args.input)
        if args.input is not None
        else load_s3_sources(args.s3_uri, endpoint_url=args.endpoint_url, aws_cli=args.aws_cli)
    )
    if not sources:
        parser.error("No UgCS JSON source files found")
    block_polygons = parse_kml_polygons(args.block_kml_dir) if args.block_kml_dir else {}
    manifest = export_route_summaries(
        sources,
        args.output,
        block_polygons=block_polygons,
        coordinate_unit=args.coordinate_unit,
        csv_name=args.csv_name,
    )
    print(
        json.dumps(
            {
                "output_dir": str(args.output),
                "source_count": manifest["source_count"],
                "route_count": manifest["route_count"],
                "csv_file_count": manifest["csv_file_count"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
