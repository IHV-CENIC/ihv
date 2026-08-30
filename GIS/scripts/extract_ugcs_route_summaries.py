#!/usr/bin/env python3
"""Write per-mission CSV summaries from UgCS route JSON exports.

The package CLI delegates shared parsing and source selection to the UgCS route CLI owner and
deterministic KML output planning to the route-output owner while this module owns summary rows
and CSV manifests.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from GIS.scripts.ugcs_route_cli import (
    build_route_export_parser,
    run_route_export_command,
)
from GIS.scripts.ugcs_route_outputs import plan_route_boundary_outputs
from GIS.scripts.ugcs_route_summary_rows import route_summary_rows
from GIS.scripts.ugcs_route_sources import SourcePayload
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

    parser = build_route_export_parser(
        description="Write per-mission CSV summaries from UgCS route JSON exports.",
        output_help="Output directory containing per-source KML folders",
    )
    parser.add_argument(
        "--archive-boundary-source",
        type=Path,
        help="Explicit archived KML/KMZ source; the default reads live PostGIS boundaries.",
    )
    parser.add_argument(
        "--csv-name",
        default="route-summary.csv",
        help="CSV filename to write inside each source folder.",
    )
    return parser


def _route_summary_report(
    args: argparse.Namespace,
    sources: Sequence[SourcePayload],
) -> dict[str, Any]:
    """Run the route-summary export and return its concise command report.

    Args:
        args: Parsed route-summary arguments.
        sources: Loaded local or S3 UgCS mission payloads.

    Returns:
        JSON-ready output path and generated-summary counts.
    """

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
    return {
        "output_dir": str(args.output),
        "source_count": manifest["source_count"],
        "route_count": manifest["route_count"],
        "csv_file_count": manifest["csv_file_count"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the UgCS route-summary CLI.

    Args:
        argv: Optional arguments excluding the executable name.

    Returns:
        Zero after the per-source CSV files and summary manifest are written.
    """

    return run_route_export_command(
        build_arg_parser(),
        _route_summary_report,
        argv,
    )


if __name__ == "__main__":
    sys.exit(main())
