"""Regression tests for map-ingestion CLI composition and direct registry ownership."""

from __future__ import annotations

import argparse
from pathlib import Path

from ingestion.commands import cli as ingestion_cli
from ingestion.commands import cli_catalog_report_commands
from ingestion.commands import cli_dataset_commands
from ingestion.commands import cli_derivative_commands
from ingestion.commands import cli_intake_workflow_commands
from ingestion.commands import cli_reference_commands
from ingestion.commands import cli_sorted_media_commands
from ingestion.commands import cli_unsorted_intake_commands
from ingestion.commands import cli_command_registry
from ingestion.commands import cli_commands
from ingestion.commands import cli_output
from ingestion.commands import cli_parser
from ingestion.commands import cli_report_parser
from ingestion.commands.cli_command_specs import CatalogCommand, DirectCommand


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

    owners = (
        (cli_dataset_commands, {"assets", "process", "publish", "register", "search"}),
        (cli_catalog_report_commands, {"ingest-sorted-s3", "publish-report", "stac-register"}),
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
        (cli_derivative_commands, {"derivative-plan", "i360-stitch-jobs"}),
        (
            cli_reference_commands,
            {"load-boundaries", "load-probe-depths", "load-sensors", "migrate-gis-reference"},
        ),
    )
    registered = cli_command_registry.COMMANDS
    assert sum(len(owner.COMMANDS) for owner, _ in owners) == len(registered) == 21
    for owner, expected_names in owners:
        assert owner.__all__ == ["COMMANDS"]
        assert {command.name for command in owner.COMMANDS} == expected_names
        assert all(registered[command.name] is command for command in owner.COMMANDS)
        assert all(
            command.add_parser.__module__ == owner.__name__ for command in owner.COMMANDS
        )
        assert all(command.run.__module__ == owner.__name__ for command in owner.COMMANDS)
        assert all(
            name not in owner.__dict__
            for name in (
                "COMMAND_PARSERS",
                "CATALOG_COMMANDS",
                "POST_CATALOG_COMMANDS",
                "EARLY_COMMANDS",
                "LIVE_SOURCE_COMMANDS",
            )
        )
    assert {
        name for name, command in registered.items() if isinstance(command, CatalogCommand)
    } == {
        "assets",
        "process",
        "publish",
        "register",
        "search",
        "ingest-sorted-s3",
        "publish-report",
        "stac-register",
    }
    assert {
        name
        for name, command in registered.items()
        if isinstance(command, DirectCommand) and not command.requires_catalog
    } == {
        "i360-stitch-jobs",
        "load-boundaries",
        "load-probe-depths",
        "load-sensors",
        "migrate-gis-reference",
    }
    parser = cli_parser.build_parser()
    subcommands = next(
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    )
    assert tuple(subcommands.choices) == cli_command_registry.COMMAND_ORDER
    assert set(subcommands.choices) == set(registered)
    assert cli_parser.__all__ == ["build_parser"]
    assert cli_output.__all__ == ["json_command_result", "report_command_result"]

    assert not Path("ingestion/cli_catalog_commands.py").exists()
    assert not Path("ingestion/cli_intake_commands.py").exists()
    assert not Path("ingestion/cli_report_commands.py").exists()
    cli_source = Path(ingestion_cli.__file__).read_text(encoding="utf-8")
    parser_source = Path(cli_parser.__file__).read_text(encoding="utf-8")
    assert "if args.command" not in cli_source
    assert "run_with_args" not in cli_source
    assert "subcommands.add_parser(" not in parser_source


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
