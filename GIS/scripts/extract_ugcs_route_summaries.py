#!/usr/bin/env python3
"""Write per-mission CSV summaries from UgCS route JSON exports.

The package CLI shares source selection, coordinate parsing, and deterministic KML output
planning with the boundary exporter while this module owns summary rows and CSV manifests.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from GIS.scripts.ugcs_route_points import add_coordinate_unit_argument
from GIS.scripts.ugcs_route_source_arguments import add_source_arguments
from GIS.scripts.ugcs_route_outputs import (
    DEFAULT_ROUTE_OUTPUT_DIR as _DEFAULT_ROUTE_OUTPUT_DIR,
    plan_route_boundary_outputs,
)
from GIS.scripts.ugcs_route_summary_rows import route_summary_rows
from GIS.scripts.ugcs_route_sources import (
    SourcePayload,
    load_sources,
)
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.postgis_reference import load_postgis_block_polygons
from scripts.json_helpers import write_json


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


def export_route_summaries(
    sources: Sequence[SourcePayload],
    output_dir: Path,
    *,
    block_polygons: BlockPolygons | None = None,
    coordinate_unit: str = "auto",
    csv_name: str = "route-summary.csv",
) -> dict[str, Any]:
    """Write one route-summary CSV beside each source folder's route KML files.

    Args:
        sources: UgCS JSON source payloads to summarize.
        output_dir: Directory containing or receiving per-source route-boundary folders.
        block_polygons: Optional block polygons used to infer route coverage.
        coordinate_unit: Input coordinate unit, matching the boundary extractor choices.
        csv_name: CSV filename to write inside each source folder.

    Returns:
        Manifest payload describing generated CSV files and summarized route counts.
    """

    output_dir.mkdir(parents=True, exist_ok=True)
    route_sources = [source for source in sources if _has_mission_routes(source)]
    source_summaries: list[dict[str, Any]] = []
    route_count = 0
    for source in sorted(route_sources, key=lambda item: item.name.lower()):
        boundary_outputs = plan_route_boundary_outputs(
            source,
            coordinate_unit=coordinate_unit,
        )
        source_dir = output_dir / boundary_outputs.output_folder
        source_dir.mkdir(parents=True, exist_ok=True)
        rows = route_summary_rows(
            source,
            block_polygons=block_polygons,
            coordinate_unit=coordinate_unit,
            boundary_outputs=boundary_outputs,
        )
        csv_path = source_dir / csv_name
        _write_csv(csv_path, rows)
        route_count += len(rows)
        source_summaries.append(
            {
                "source_file": source.name,
                "source_uri": source.uri,
                "output_folder": boundary_outputs.output_folder,
                "csv_file": f"{boundary_outputs.output_folder}/{csv_name}",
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
    write_json(output_dir / "route-summary-manifest.json", manifest, sort_keys=True)
    return manifest


def _has_mission_routes(source: SourcePayload) -> bool:
    """Return whether a source payload looks like a UgCS mission route export."""

    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return False
    return isinstance(mission.get("routes"), list)


def _write_csv(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    """Write route summary rows to CSV."""

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(cast(Any, rows))


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the route-summary CLI parser.

    Returns:
        Parser with shared source and coordinate options plus summary-export settings.
    """

    parser = argparse.ArgumentParser(
        description="Write per-mission CSV summaries from UgCS route JSON exports."
    )
    add_source_arguments(parser)
    parser.add_argument(
        "--output",
        type=Path,
        default=_DEFAULT_ROUTE_OUTPUT_DIR,
        help=(
            "Output directory containing per-source KML folders "
            f"(default: {_DEFAULT_ROUTE_OUTPUT_DIR})."
        ),
    )
    parser.add_argument(
        "--archive-boundary-source",
        type=Path,
        help="Explicit archived KML/KMZ source; the default reads live PostGIS boundaries.",
    )
    add_coordinate_unit_argument(parser)
    parser.add_argument(
        "--csv-name",
        default="route-summary.csv",
        help="CSV filename to write inside each source folder.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the UgCS route-summary CLI.

    Args:
        argv: Optional arguments excluding the executable name.

    Returns:
        Zero after the per-source CSV files and summary manifest are written.
    """

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    sources = load_sources(
        input_path=args.input,
        s3_uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        aws_cli=args.aws_cli,
    )
    if not sources:
        parser.error("No UgCS JSON source files found")
    block_polygons = (
        parse_kml_polygons(args.archive_boundary_source)
        if args.archive_boundary_source
        else load_postgis_block_polygons()
    )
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
