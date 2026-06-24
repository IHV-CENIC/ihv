#!/usr/bin/env python3
"""Extract UgCS route polygon boundaries into per-route KML files."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from GIS.kmz.kml_tree_helpers import KML, KML_NS_URI  # noqa: E402
from GIS.scripts.coordinate_parsing import format_decimal  # noqa: E402
from GIS.scripts.text_normalization import normalize_text  # noqa: E402


GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = GIS_ROOT / "ugcs-export-2026-06-24-boundaries"
DEFAULT_SOURCE_S3_URI = "s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/"
DEFAULT_ENDPOINT_URL = "https://s3-west.nrp-nautilus.io"
COORDINATE_UNITS = ("auto", "degrees", "radians")
UNSAFE_PATH_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class SourcePayload:
    """One UgCS export JSON payload and its source metadata."""

    name: str
    uri: str
    payload: Mapping[str, Any]


@dataclass(frozen=True)
class UgcsPoint:
    """One KML-ready coordinate extracted from a UgCS route export."""

    latitude: float
    longitude: float
    altitude: float | None = None

    def to_kml_coordinate(self) -> str:
        """Render the point in KML ``lon,lat,alt`` coordinate order."""
        lon = format_decimal(self.longitude)
        lat = format_decimal(self.latitude)
        if self.altitude is None:
            return f"{lon},{lat},0"
        return f"{lon},{lat},{format_decimal(self.altitude)}"


@dataclass(frozen=True)
class UgcsBoundaryPolygon:
    """One polygon segment extracted from a UgCS route."""

    segment_index: int
    segment_type: str
    points: tuple[UgcsPoint, ...]


@dataclass(frozen=True)
class UgcsRouteBoundaries:
    """Boundary polygons extracted from one route."""

    source_name: str
    source_uri: str
    mission_name: str
    route_name: str
    route_index: int
    polygons: tuple[UgcsBoundaryPolygon, ...]


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """Parse an ``s3://`` URI into bucket and prefix components."""
    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    body = value[5:]
    bucket, _, prefix = body.partition("/")
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    return bucket, prefix.strip("/")


def safe_path_component(value: str, *, fallback: str = "unnamed") -> str:
    """Return a readable filesystem-safe path component."""
    text = normalize_text(value)
    text = text.replace("/", " - ")
    text = UNSAFE_PATH_CHARS_RE.sub("-", text)
    text = WHITESPACE_RE.sub(" ", text).strip(" .-_")
    return text or fallback


def extract_route_boundaries(
    source: SourcePayload,
    *,
    coordinate_unit: str = "auto",
) -> tuple[list[UgcsRouteBoundaries], list[str]]:
    """Extract polygon-bearing routes from one UgCS JSON payload.

    Args:
        source: UgCS export payload and source metadata.
        coordinate_unit: ``auto``, ``degrees``, or ``radians``. UgCS exports observed in this
            repo store coordinates in radians, while KML requires degrees.

    Returns:
        A pair of polygon-bearing route records and skipped route names.
    """
    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")

    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return [], []

    mission_name = normalize_text(mission.get("name")) or Path(source.name).stem
    routes = mission.get("routes")
    if not isinstance(routes, list):
        return [], []

    extracted: list[UgcsRouteBoundaries] = []
    skipped: list[str] = []
    for route_index, route_payload in enumerate(routes, start=1):
        if not isinstance(route_payload, Mapping):
            continue
        route_name = normalize_text(route_payload.get("name")) or f"Route {route_index}"
        segments = route_payload.get("segments")
        if not isinstance(segments, list):
            skipped.append(route_name)
            continue
        polygons = _extract_route_polygons(
            segments,
            coordinate_unit=coordinate_unit,
        )
        if not polygons:
            skipped.append(route_name)
            continue
        extracted.append(
            UgcsRouteBoundaries(
                source_name=source.name,
                source_uri=source.uri,
                mission_name=mission_name,
                route_name=route_name,
                route_index=route_index,
                polygons=tuple(polygons),
            )
        )
    return extracted, skipped


def _extract_route_polygons(
    segments: Sequence[Any],
    *,
    coordinate_unit: str,
) -> list[UgcsBoundaryPolygon]:
    """Extract all valid polygon segments from a route segment list."""
    polygons: list[UgcsBoundaryPolygon] = []
    for segment_index, segment in enumerate(segments, start=1):
        if not isinstance(segment, Mapping):
            continue
        polygon = segment.get("polygon")
        if not isinstance(polygon, Mapping):
            continue
        points_payload = polygon.get("points")
        if not isinstance(points_payload, list):
            continue
        points = _coerce_polygon_points(points_payload, coordinate_unit=coordinate_unit)
        if len(points) < 4:
            continue
        polygons.append(
            UgcsBoundaryPolygon(
                segment_index=segment_index,
                segment_type=normalize_text(segment.get("type")) or "Polygon",
                points=tuple(points),
            )
        )
    return polygons


def _coerce_polygon_points(
    points_payload: Sequence[Any],
    *,
    coordinate_unit: str,
) -> list[UgcsPoint]:
    """Normalize UgCS polygon points into a closed KML coordinate ring."""
    points: list[UgcsPoint] = []
    for payload in points_payload:
        point = _coerce_point(payload, coordinate_unit=coordinate_unit)
        if point is not None:
            points.append(point)
    if len(points) < 3:
        return []
    if not _same_horizontal_point(points[0], points[-1]):
        points.append(points[0])
    return points


def _coerce_point(payload: Any, *, coordinate_unit: str) -> UgcsPoint | None:
    """Normalize one UgCS latitude/longitude payload."""
    if not isinstance(payload, Mapping):
        return None
    lat = _coerce_float(payload.get("latitude"))
    lon = _coerce_float(payload.get("longitude"))
    if lat is None or lon is None:
        return None
    lat, lon = _convert_coordinate_pair(lat, lon, coordinate_unit=coordinate_unit)
    altitude = _coerce_float(payload.get("altitude"))
    return UgcsPoint(latitude=lat, longitude=lon, altitude=altitude)


def _coerce_float(value: Any) -> float | None:
    """Return a finite float when a payload value is numeric."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _convert_coordinate_pair(
    latitude: float,
    longitude: float,
    *,
    coordinate_unit: str,
) -> tuple[float, float]:
    """Convert one coordinate pair to KML degrees."""
    if coordinate_unit == "degrees":
        return latitude, longitude
    if coordinate_unit == "radians" or _looks_like_radians(latitude, longitude):
        return math.degrees(latitude), math.degrees(longitude)
    return latitude, longitude


def _looks_like_radians(latitude: float, longitude: float) -> bool:
    """Return whether a coordinate pair is inside radian latitude/longitude bounds."""
    return abs(latitude) <= (math.pi / 2 + 1e-9) and abs(longitude) <= (math.pi + 1e-9)


def _same_horizontal_point(first: UgcsPoint, second: UgcsPoint) -> bool:
    """Return whether two points share the same lat/lon for ring closure."""
    return (
        math.isclose(first.latitude, second.latitude, abs_tol=1e-10)
        and math.isclose(first.longitude, second.longitude, abs_tol=1e-10)
    )


def write_route_boundary_kml(route: UgcsRouteBoundaries, output_path: Path) -> None:
    """Write one route's boundary polygons to a KML document."""
    ET.register_namespace("", KML_NS_URI)
    root = ET.Element(f"{KML}kml")
    document = ET.SubElement(root, f"{KML}Document")
    _child_text(document, "name", f"{route.route_name} boundaries")
    _child_text(document, "description", _route_description(route))
    _append_boundary_style(document)

    for ordinal, polygon in enumerate(route.polygons, start=1):
        placemark = ET.SubElement(document, f"{KML}Placemark")
        suffix = "" if len(route.polygons) == 1 else f" {ordinal}"
        _child_text(placemark, "name", f"{route.route_name} boundary{suffix}")
        _child_text(placemark, "styleUrl", "#ugcs-route-boundary")
        _append_extended_data(placemark, route, polygon)
        polygon_el = ET.SubElement(placemark, f"{KML}Polygon")
        _child_text(polygon_el, "tessellate", "1")
        _child_text(polygon_el, "altitudeMode", "clampToGround")
        outer = ET.SubElement(polygon_el, f"{KML}outerBoundaryIs")
        ring = ET.SubElement(outer, f"{KML}LinearRing")
        _child_text(
            ring,
            "coordinates",
            " ".join(point.to_kml_coordinate() for point in polygon.points),
        )

    ET.indent(root, space="  ")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(output_path, encoding="utf-8", xml_declaration=True)


def export_route_boundaries(
    sources: Sequence[SourcePayload],
    output_dir: Path,
    *,
    coordinate_unit: str = "auto",
    clean: bool = False,
) -> dict[str, Any]:
    """Write KML files for all polygon-bearing routes in a collection of UgCS sources."""
    if clean and output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    source_summaries: list[dict[str, Any]] = []
    total_routes = 0
    total_boundary_routes = 0
    total_polygons = 0
    total_files = 0

    for source in sorted(sources, key=lambda item: item.name.lower()):
        routes, skipped_routes = extract_route_boundaries(
            source,
            coordinate_unit=coordinate_unit,
        )
        total_routes += len(routes) + len(skipped_routes)
        total_boundary_routes += len(routes)
        source_dir_name = safe_path_component(Path(source.name).stem, fallback="source")
        source_dir = output_dir / source_dir_name
        used_names: Counter[str] = Counter()
        files: list[str] = []
        polygon_count = 0

        for route in routes:
            base_name = safe_path_component(
                route.route_name,
                fallback=f"route-{route.route_index}",
            )
            used_names[base_name] += 1
            suffix = "" if used_names[base_name] == 1 else f"-{used_names[base_name]}"
            output_name = f"{base_name}{suffix}.kml"
            write_route_boundary_kml(route, source_dir / output_name)
            files.append(f"{source_dir_name}/{output_name}")
            polygon_count += len(route.polygons)
            total_files += 1

        total_polygons += polygon_count
        source_summaries.append(
            {
                "source_file": source.name,
                "source_uri": source.uri,
                "output_folder": source_dir_name,
                "route_count": len(routes) + len(skipped_routes),
                "boundary_route_count": len(routes),
                "boundary_polygon_count": polygon_count,
                "kml_file_count": len(files),
                "kml_files": files,
                "skipped_routes_without_boundaries": skipped_routes,
            }
        )

    manifest = {
        "source_count": len(sources),
        "route_count": total_routes,
        "boundary_route_count": total_boundary_routes,
        "boundary_polygon_count": total_polygons,
        "kml_file_count": total_files,
        "coordinate_unit": coordinate_unit,
        "sources": source_summaries,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def load_local_sources(input_path: Path) -> list[SourcePayload]:
    """Load UgCS JSON source files from one local file or directory."""
    paths = [input_path] if input_path.is_file() else sorted(input_path.glob("*.json"))
    sources: list[SourcePayload] = []
    for path in paths:
        if _should_ignore_source_name(path.name):
            continue
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, Mapping):
            sources.append(SourcePayload(name=path.name, uri=str(path), payload=payload))
    return sources


def load_s3_sources(
    s3_uri: str,
    *,
    endpoint_url: str | None,
    aws_cli: str = "aws",
) -> list[SourcePayload]:
    """Load UgCS JSON source files directly from an S3 prefix."""
    bucket, prefix = parse_s3_uri(s3_uri)
    sources: list[SourcePayload] = []
    for key in _list_s3_json_keys(
        bucket,
        prefix,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
    ):
        name = Path(key).name
        uri = f"s3://{bucket}/{key}"
        payload = _read_s3_json(uri, endpoint_url=endpoint_url, aws_cli=aws_cli)
        if isinstance(payload, Mapping):
            sources.append(SourcePayload(name=name, uri=uri, payload=payload))
    return sources


def _list_s3_json_keys(
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    aws_cli: str,
) -> list[str]:
    """Return non-hidden JSON object keys below an S3 prefix."""
    keys: list[str] = []
    continuation_token: str | None = None
    while True:
        command = _aws_base_command(aws_cli, endpoint_url)
        command.extend(["s3api", "list-objects-v2", "--bucket", bucket])
        if prefix:
            command.extend(["--prefix", prefix])
        if continuation_token:
            command.extend(["--continuation-token", continuation_token])
        payload = _run_json_command(command)
        for item in payload.get("Contents") or []:
            if not isinstance(item, Mapping):
                continue
            key = normalize_text(item.get("Key"))
            if key.lower().endswith(".json") and not _should_ignore_source_name(
                Path(key).name
            ):
                keys.append(key)
        if not payload.get("IsTruncated"):
            break
        continuation_token = normalize_text(payload.get("NextContinuationToken")) or None
        if continuation_token is None:
            break
    return sorted(keys)


def _read_s3_json(
    uri: str,
    *,
    endpoint_url: str | None,
    aws_cli: str,
) -> Any:
    """Read one JSON object from S3 using the AWS CLI."""
    command = _aws_base_command(aws_cli, endpoint_url)
    command.extend(["s3", "cp", uri, "-"])
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(f"Failed to read {uri}: {message}")
    return json.loads(proc.stdout)


def _aws_base_command(aws_cli: str, endpoint_url: str | None) -> list[str]:
    """Build an AWS CLI command prefix."""
    command = [aws_cli]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    return command


def _run_json_command(command: Sequence[str]) -> dict[str, Any]:
    """Run a command and decode its JSON object output."""
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown command failure"
        raise RuntimeError(message)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("Command JSON output was not an object")
    return payload


def _should_ignore_source_name(name: str) -> bool:
    """Return whether a source filename is an ignored system sidecar."""
    return name.startswith(".") or name.startswith("._")


def _child_text(parent: ET.Element, tag_name: str, text: str) -> ET.Element:
    """Append a KML child element with text."""
    child = ET.SubElement(parent, f"{KML}{tag_name}")
    child.text = text
    return child


def _append_boundary_style(document: ET.Element) -> None:
    """Append a shared boundary polygon style to the KML document."""
    style = ET.SubElement(document, f"{KML}Style", {"id": "ugcs-route-boundary"})
    line_style = ET.SubElement(style, f"{KML}LineStyle")
    _child_text(line_style, "color", "ff00a5ff")
    _child_text(line_style, "width", "2")
    poly_style = ET.SubElement(style, f"{KML}PolyStyle")
    _child_text(poly_style, "color", "3300a5ff")


def _append_extended_data(
    placemark: ET.Element,
    route: UgcsRouteBoundaries,
    polygon: UgcsBoundaryPolygon,
) -> None:
    """Attach route/source metadata to a KML placemark."""
    extended = ET.SubElement(placemark, f"{KML}ExtendedData")
    for name, value in (
        ("source_file", route.source_name),
        ("source_uri", route.source_uri),
        ("mission_name", route.mission_name),
        ("route_name", route.route_name),
        ("route_index", str(route.route_index)),
        ("segment_index", str(polygon.segment_index)),
        ("segment_type", polygon.segment_type),
    ):
        data = ET.SubElement(extended, f"{KML}Data", {"name": name})
        _child_text(data, "value", value)


def _route_description(route: UgcsRouteBoundaries) -> str:
    """Return a short KML description for one extracted route."""
    return (
        f"Boundary polygons extracted from UgCS route '{route.route_name}' "
        f"in mission '{route.mission_name}' from {route.source_uri}."
    )


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the UgCS boundary-export CLI parser."""
    parser = argparse.ArgumentParser(
        description="Extract polygon boundaries from UgCS route JSON exports into KML files."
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
        help=f"Output directory for per-source KML folders (default: {DEFAULT_OUTPUT_DIR}).",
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
        "--clean",
        action="store_true",
        help="Remove the output directory before writing new KML files.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the UgCS boundary-export CLI."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    sources = (
        load_local_sources(args.input)
        if args.input is not None
        else load_s3_sources(args.s3_uri, endpoint_url=args.endpoint_url, aws_cli=args.aws_cli)
    )
    if not sources:
        parser.error("No UgCS JSON source files found")
    manifest = export_route_boundaries(
        sources,
        args.output,
        coordinate_unit=args.coordinate_unit,
        clean=args.clean,
    )
    print(
        json.dumps(
            {
                "output_dir": str(args.output),
                "source_count": manifest["source_count"],
                "boundary_route_count": manifest["boundary_route_count"],
                "boundary_polygon_count": manifest["boundary_polygon_count"],
                "kml_file_count": manifest["kml_file_count"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
