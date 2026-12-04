"""Compose ingestion command declarations in their stable CLI help order."""

from __future__ import annotations

import ingestion.commands.cli_catalog_report_commands as _catalog_report_commands
import ingestion.commands.cli_dataset_commands as _dataset_commands
import ingestion.commands.cli_derivative_commands as _derivative_commands
import ingestion.commands.cli_intake_workflow_commands as _intake_workflow_commands
import ingestion.commands.cli_reference_commands as _reference_commands
import ingestion.commands.cli_sorted_media_commands as _sorted_media_commands
import ingestion.commands.cli_unsorted_intake_commands as _unsorted_intake_commands
from ingestion.commands.cli_command_specs import CommandSpec

COMMAND_ORDER = (
    "register",
    "assets",
    "process",
    "publish",
    "search",
    "scan-s3",
    "ingest-sorted-s3",
    "metadata-report",
    "unsorted-intake",
    "spatial-classify",
    "asset-organize",
    "derivative-plan",
    "i360-stitch-jobs",
    "storage-locations",
    "stac-register",
    "publish-report",
    "sorting-approval-plan",
    "load-boundaries",
    "load-probe-depths",
    "load-sensors",
    "migrate-gis-reference",
)


def _collect_commands(*groups: tuple[CommandSpec, ...]) -> dict[str, CommandSpec]:
    """Collect one parser and handler declaration per ordered command.

    Raises:
        RuntimeError: If command owners duplicate, omit or add an unordered command.
    """

    commands: dict[str, CommandSpec] = {}
    for group in groups:
        for command in group:
            if command.name in commands:
                raise RuntimeError(
                    f"duplicate map-ingestion CLI command owner: {command.name}"
                )
            commands[command.name] = command
    ordered_commands = set(COMMAND_ORDER)
    if commands.keys() != ordered_commands:
        missing = ", ".join(sorted(ordered_commands - commands.keys())) or "none"
        unexpected = ", ".join(sorted(commands.keys() - ordered_commands)) or "none"
        raise RuntimeError(
            f"map-ingestion CLI command registry mismatch: missing={missing}; "
            f"unexpected={unexpected}"
        )
    return commands


COMMANDS = _collect_commands(
    _dataset_commands.COMMANDS,
    _catalog_report_commands.COMMANDS,
    _sorted_media_commands.COMMANDS,
    _unsorted_intake_commands.COMMANDS,
    _intake_workflow_commands.COMMANDS,
    _derivative_commands.COMMANDS,
    _reference_commands.COMMANDS,
)
