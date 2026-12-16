"""Regression coverage for the focused UgCS route-geometry owner modules."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from importlib.util import find_spec
import json
from pathlib import Path

import pytest

from gis.common import kml_tree_mutations
from gis.ugcs import extract_route_boundaries as extract_ugcs_route_boundaries
from gis.ugcs import extract_route_summaries as extract_ugcs_route_summaries
from gis.ugcs import route_boundaries as ugcs_route_boundaries
from gis.ugcs import route_cli as ugcs_route_cli
from gis.ugcs import route_coverage as ugcs_route_coverage
from gis.ugcs import route_outputs as ugcs_route_outputs
from gis.ugcs import route_points as ugcs_route_points
from gis.ugcs import route_source_arguments as ugcs_route_source_arguments
from gis.ugcs import route_sources as ugcs_route_sources


def test_ugcs_route_geometry_contracts_use_focused_direct_owners() -> None:
    """Keep coordinate, boundary, and coverage contracts out of one catch-all module."""

    assert find_spec("gis.ugcs.route_geometry") is None
    assert ugcs_route_points.__all__ == [
        "COORDINATE_UNITS",
        "UgcsPoint",
        "add_coordinate_unit_argument",
        "closed_polygon_points",
        "coerce_route_point",
        "route_points_from_segments",
    ]
    assert not hasattr(ugcs_route_points, "_coerce_float")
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
    assert ugcs_route_cli.__all__ == [
        "build_route_export_parser",
        "parse_route_export_sources",
        "run_route_export_command",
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

    for module, operation in (
        (
            extract_ugcs_route_boundaries,
            extract_ugcs_route_boundaries._boundary_export_report,
        ),
        (
            extract_ugcs_route_summaries,
            extract_ugcs_route_summaries._route_summary_report,
        ),
    ):
        assert module.main.func is ugcs_route_cli.run_route_export_command
        assert module.main.args == ()
        assert module.main.keywords == {
            "parser_builder": module.build_arg_parser,
            "operation": operation,
        }
        assert not hasattr(module, "run_route_export_command")
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "build_route_export_parser(" in source
        assert "def main(" not in source
        assert "main = partial(" in source
        assert "parse_route_export_sources(" not in source
        assert "emit_json_report(" not in source
        assert "add_source_arguments(parser)" not in source
        assert "add_coordinate_unit_argument(parser)" not in source
        assert "add_mutually_exclusive_group" not in source
        assert "load_local_sources" not in source
        assert "load_s3_sources" not in source
        assert not hasattr(module, "DEFAULT_OUTPUT_DIR")
    summary_source = Path(extract_ugcs_route_summaries.__file__).read_text(encoding="utf-8")
    assert "from gis.ugcs.extract_route_boundaries import" not in summary_source


def test_ugcs_route_boundary_kml_uses_shared_tree_mutation_owner() -> None:
    """Keep namespaced KML child creation with the canonical mutation owner."""

    assert extract_ugcs_route_boundaries._set_child_text is (kml_tree_mutations.set_child_text)
    source = Path(extract_ugcs_route_boundaries.__file__).read_text(encoding="utf-8")
    assert "def _child_text(" not in source
    assert 'ET.SubElement(parent, f"{KML}{tag_name}")' not in source


def test_ugcs_route_cli_resolves_shared_source_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load both route commands through one local-or-S3 argument adapter."""

    source = ugcs_route_sources.SourcePayload(
        name="mission.json",
        uri="mission.json",
        payload={"mission": {"routes": []}},
    )
    requests: list[dict[str, object]] = []

    def load_sources(**kwargs: object) -> list[ugcs_route_sources.SourcePayload]:
        requests.append(kwargs)
        return [source]

    monkeypatch.setattr(ugcs_route_cli, "load_sources", load_sources)
    args, sources = ugcs_route_cli.parse_route_export_sources(
        extract_ugcs_route_boundaries.build_arg_parser(),
        ["--input", "mission.json", "--coordinate-unit", "degrees"],
    )

    assert args.coordinate_unit == "degrees"
    assert sources == [source]
    assert requests == [
        {
            "input_path": Path("mission.json"),
            "s3_uri": None,
            "endpoint_url": None,
            "aws_cli": "aws",
        }
    ]


def test_ugcs_route_cli_rejects_an_empty_selected_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain the shared argparse exit-2 contract when no UgCS JSON is found."""

    monkeypatch.setattr(ugcs_route_cli, "load_sources", lambda **_kwargs: [])

    with pytest.raises(SystemExit) as raised:
        ugcs_route_cli.parse_route_export_sources(
            extract_ugcs_route_summaries.build_arg_parser(),
            ["--input", "empty"],
        )

    assert raised.value.code == 2


def test_ugcs_route_cli_runs_one_shared_report_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Resolve sources, run the command-specific export, and emit its JSON report once."""

    source = ugcs_route_sources.SourcePayload(
        name="mission.json",
        uri="mission.json",
        payload={"mission": {"routes": []}},
    )
    monkeypatch.setattr(ugcs_route_cli, "load_sources", lambda **_kwargs: [source])
    observed: list[tuple[str, Sequence[ugcs_route_sources.SourcePayload]]] = []

    def operation(
        args: argparse.Namespace,
        sources: Sequence[ugcs_route_sources.SourcePayload],
    ) -> dict[str, object]:
        """Capture the adapter inputs and return a command-specific report."""

        observed.append((args.coordinate_unit, sources))
        return {"coordinate_unit": args.coordinate_unit, "source_count": len(sources)}

    status = ugcs_route_cli.run_route_export_command(
        ["--input", "mission.json", "--coordinate-unit", "degrees"],
        parser_builder=extract_ugcs_route_boundaries.build_arg_parser,
        operation=operation,
    )

    assert status == 0
    assert observed == [("degrees", [source])]
    assert json.loads(capsys.readouterr().out) == {
        "coordinate_unit": "degrees",
        "source_count": 1,
    }
