#!/usr/bin/env python3
"""Extract UgCS route polygon boundaries into per-route KML files."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from GIS.kmz.kml_tree_helpers import KML, KML_NS_URI  # noqa: E402
from GIS.scripts.ugcs_route_geometry import (  # noqa: E402
    COORDINATE_UNITS,
    UgcsBoundaryPolygon,
    UgcsRouteBoundaries,
    extract_route_boundaries,
)
from GIS.scripts.ugcs_route_sources import (  # noqa: E402
    DEFAULT_ENDPOINT_URL,
    DEFAULT_SOURCE_S3_URI,
    SourcePayload,
    load_local_sources,
    load_s3_sources,
    safe_path_component,
)


GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = GIS_ROOT / "ugcs-export-2026-06-24-boundaries"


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
