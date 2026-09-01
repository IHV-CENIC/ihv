"""Regression tests for map-ingestion CLI composition and direct registry ownership."""

from __future__ import annotations

import argparse
from pathlib import Path

from map.ingestion import cli as ingestion_cli
from map.ingestion import (
    cli_catalog_report_commands,
    cli_dataset_commands,
    cli_derivative_commands,
    cli_intake_workflow_commands,
    cli_reference_commands,
    cli_sorted_media_commands,
    cli_unsorted_intake_commands,
)
from map.ingestion import cli_commands, cli_output, cli_parser, cli_report_parser


def test_cli_exposes_only_entrypoint_operations() -> None:
    """Keep process entry and command dispatch on their direct owner modules."""

    for name in (
        "attach_asset",
        "boundary_records_from_source",
        "build_parser",
        "catalog_store_from_settings",
        "register_dataset",
        "run_command",
        "run_with_args",
        "run_asset_organize_command",
        "scan_sorted_media",
        "sensor_records_from_csv",
    ):
        assert name not in ingestion_cli.__dict__
    assert ingestion_cli.__all__ == ["main"]
    assert cli_commands.__all__ == ["run_command"]
    assert "run_with_args" not in cli_commands.__dict__


def test_command_registry_covers_every_ingestion_subcommand_once() -> None:
    """Protect direct parser and dispatcher ownership for every CLI command."""

    command_groups = (
        cli_commands._EARLY_COMMANDS,
        cli_commands._LIVE_SOURCE_COMMANDS,
        cli_commands._CATALOG_COMMANDS,
        cli_commands._POST_CATALOG_COMMANDS,
    )
    registered_commands = set().union(*(set(group) for group in command_groups))
    parser_groups = (
        cli_dataset_commands.COMMAND_PARSERS,
        cli_catalog_report_commands.COMMAND_PARSERS,
        cli_sorted_media_commands.COMMAND_PARSERS,
        cli_unsorted_intake_commands.COMMAND_PARSERS,
        cli_intake_workflow_commands.COMMAND_PARSERS,
        cli_derivative_commands.COMMAND_PARSERS,
        cli_reference_commands.COMMAND_PARSERS,
    )
    parser_commands = set().union(*(set(group) for group in parser_groups))

    assert sum(len(group) for group in command_groups) == len(registered_commands)
    assert sum(len(group) for group in parser_groups) == len(parser_commands)
    assert registered_commands == {
        "asset-organize",
        "assets",
        "derivative-plan",
        "i360-stitch-jobs",
        "ingest-sorted-s3",
        "load-boundaries",
        "load-sensors",
        "migrate-gis-reference",
        "metadata-report",
        "process",
        "publish",
        "publish-report",
        "register",
        "scan-s3",
        "search",
        "sorting-approval-plan",
        "spatial-classify",
        "stac-register",
        "storage-locations",
        "unsorted-intake",
    }
    assert parser_commands == registered_commands
    assert cli_parser.__all__ == ["build_parser"]
    assert cli_output.__all__ == ["json_command_result", "report_command_result"]
    assert cli_reference_commands.__all__ == ["COMMAND_PARSERS", "LIVE_SOURCE_COMMANDS"]

    catalog_owners = (
        (
            cli_dataset_commands,
            {"assets", "process", "publish", "register", "search"},
        ),
        (
            cli_catalog_report_commands,
            {"ingest-sorted-s3", "publish-report", "stac-register"},
        ),
    )
    for owner, expected_commands in catalog_owners:
        assert owner.__all__ == ["CATALOG_COMMANDS", "COMMAND_PARSERS"]
        assert set(owner.CATALOG_COMMANDS) == expected_commands
        assert set(owner.COMMAND_PARSERS) == expected_commands
        assert "LIVE_SOURCE_COMMANDS" not in owner.__dict__
        assert all(name not in owner.__dict__ for name in ("Any", "Callable", "argparse"))

    post_catalog_owners = (
        (cli_sorted_media_commands, {"metadata-report", "scan-s3"}),
        (cli_unsorted_intake_commands, {"unsorted-intake"}),
        (
            cli_intake_workflow_commands,
            {
                "asset-organize",
                "sorting-approval-plan",
                "spatial-classify",
                "storage-locations",
            },
        ),
    )
    for owner, expected_commands in post_catalog_owners:
        assert owner.__all__ == ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
        assert set(owner.COMMAND_PARSERS) == expected_commands
        assert set(owner.POST_CATALOG_COMMANDS) == expected_commands
        assert all(name not in owner.__dict__ for name in ("Any", "Callable", "argparse"))

    assert not Path("map/ingestion/cli_catalog_commands.py").exists()
    assert not Path("map/ingestion/cli_intake_commands.py").exists()
    assert not Path("map/ingestion/cli_report_commands.py").exists()
    cli_source = Path(ingestion_cli.__file__).read_text(encoding="utf-8")
    parser_source = Path(cli_parser.__file__).read_text(encoding="utf-8")
    assert "if args.command" not in cli_source
    assert "run_with_args" not in cli_source
    assert "add_parser(" not in parser_source


def test_report_command_parsers_have_one_shared_owner() -> None:
    """Preserve required input-report coverage across direct command owners."""

    report_commands = {
        "asset-organize",
        "derivative-plan",
        "i360-stitch-jobs",
        "publish-report",
        "sorting-approval-plan",
        "spatial-classify",
        "stac-register",
        "storage-locations",
    }
    parser = cli_parser.build_parser()
    subcommands = next(
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    )
    for command in report_commands:
        actions = {action.dest: action for action in subcommands.choices[command]._actions}
        assert actions["report"].required is True

    owners = (
        cli_catalog_report_commands,
        cli_derivative_commands,
        cli_intake_workflow_commands,
    )
    owner_sources = [Path(owner.__file__).read_text(encoding="utf-8") for owner in owners]
    assert all('add_argument("--report"' not in source for source in owner_sources)
    assert sum(source.count("add_report_command_parser(") for source in owner_sources) == 8
    assert cli_report_parser.__all__ == ["add_report_command_parser"]
