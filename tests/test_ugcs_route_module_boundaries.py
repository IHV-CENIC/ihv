"""Regression coverage for the focused UgCS route-geometry owner modules."""

from __future__ import annotations

import argparse
from importlib.util import find_spec
from pathlib import Path

from GIS.scripts import (
    extract_ugcs_route_boundaries,
    extract_ugcs_route_summaries,
    ugcs_route_boundaries,
    ugcs_route_coverage,
    ugcs_route_outputs,
    ugcs_route_points,
    ugcs_route_source_arguments,
    ugcs_route_sources,
)


def test_ugcs_route_geometry_contracts_use_focused_direct_owners() -> None:
    """Keep coordinate, boundary, and coverage contracts out of one catch-all module."""

    assert find_spec("GIS.scripts.ugcs_route_geometry") is None
    assert ugcs_route_points.__all__ == [
        "COORDINATE_UNITS",
        "UgcsPoint",
        "add_coordinate_unit_argument",
        "closed_polygon_points",
        "coerce_route_point",
        "route_points_from_segments",
    ]
    assert ugcs_route_boundaries.__all__ == [
        "UgcsBoundaryPolygon",
        "UgcsRouteBoundaries",
        "extract_route_boundaries",
    ]
    assert ugcs_route_coverage.__all__ == ["route_blocks_covered"]


def test_ugcs_route_entrypoints_use_shared_direct_cli_owners() -> None:
    """Keep source, coordinate, and output defaults out of command-to-command imports."""

    parser = argparse.ArgumentParser()
    ugcs_route_points.add_coordinate_unit_argument(parser)
    assert parser.parse_args([]).coordinate_unit == "auto"
    assert parser.parse_args(["--coordinate-unit", "radians"]).coordinate_unit == "radians"

    boundary_args = extract_ugcs_route_boundaries.build_arg_parser().parse_args(
        ["--input", "mission.json", "--clean"]
    )
    summary_args = extract_ugcs_route_summaries.build_arg_parser().parse_args(
        ["--input", "mission.json", "--csv-name", "routes.csv"]
    )
    assert boundary_args.output == ugcs_route_outputs.DEFAULT_ROUTE_OUTPUT_DIR
    assert boundary_args.clean is True
    assert summary_args.output == ugcs_route_outputs.DEFAULT_ROUTE_OUTPUT_DIR
    assert summary_args.csv_name == "routes.csv"

    assert ugcs_route_sources.__all__ == [
        "SourcePayload",
        "load_local_sources",
        "load_s3_sources",
        "load_sources",
    ]
    assert ugcs_route_source_arguments.__all__ == [
        "DEFAULT_ENDPOINT_URL",
        "DEFAULT_SOURCE_S3_URI",
        "add_source_arguments",
    ]
    assert ugcs_route_outputs.__all__ == [
        "DEFAULT_ROUTE_OUTPUT_DIR",
        "RouteBoundaryOutput",
        "SourceRouteBoundaryOutputs",
        "plan_route_boundary_outputs",
        "safe_path_component",
    ]
    assert not hasattr(ugcs_route_sources, "add_source_arguments")
    assert not hasattr(ugcs_route_sources, "safe_path_component")

    for module in (extract_ugcs_route_boundaries, extract_ugcs_route_summaries):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "add_source_arguments(parser)" in source
        assert "add_coordinate_unit_argument(parser)" in source
        assert "add_mutually_exclusive_group" not in source
        assert "load_local_sources" not in source
        assert "load_s3_sources" not in source
        assert not hasattr(module, "DEFAULT_OUTPUT_DIR")
    summary_source = Path(extract_ugcs_route_summaries.__file__).read_text(encoding="utf-8")
    assert "from GIS.scripts.extract_ugcs_route_boundaries import" not in summary_source
