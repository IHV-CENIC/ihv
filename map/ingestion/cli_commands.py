"""Dispatch map-ingestion commands through direct command-family owners.

The process entrypoint owns parsing and JSON rendering. This composition root preserves the
established initialization phases while catalog, intake, derivative, and live-reference owners
define the individual command adapters.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from typing import Any, TypeVar

import map.ingestion.catalog_backends as _catalog_backends
import map.ingestion.cli_catalog_report_commands as _catalog_report_commands
import map.ingestion.cli_dataset_commands as _dataset_commands
import map.ingestion.cli_derivative_commands as _derivative_commands
import map.ingestion.cli_intake_workflow_commands as _intake_workflow_commands
import map.ingestion.cli_reference_commands as _reference_commands
import map.ingestion.cli_sorted_media_commands as _sorted_media_commands
import map.ingestion.cli_unsorted_intake_commands as _unsorted_intake_commands

_CommandHandler = Callable[[argparse.Namespace], dict[str, Any]]
_CatalogCommandHandler = Callable[[argparse.Namespace, Any], dict[str, Any]]
_Handler = TypeVar("_Handler", bound=Callable[..., dict[str, Any]])


def run_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run one parsed ingestion command through its registered direct owner.

    Commands that historically bypassed generic catalog initialization still do so. Every
    remaining command initializes the configured catalog before dispatch, including report and
    scanner commands that do not consume the resulting store, preserving the established CLI
    startup and validation contract.

    Args:
        args: Parsed command-line arguments from
            :func:`map.ingestion.cli_parser.build_parser`.

    Returns:
        JSON-serializable result payload from the selected command owner.

    Raises:
        ValueError: If ``args.command`` does not name a registered command.
    """

    if handler := _EARLY_COMMANDS.get(args.command):
        return handler(args)
    if handler := _LIVE_SOURCE_COMMANDS.get(args.command):
        return handler(args)

    store = _catalog_backends.catalog_store_from_settings(
        store_kind=args.store_kind,
        store_root=args.store_root,
    )
    if catalog_handler := _CATALOG_COMMANDS.get(args.command):
        return catalog_handler(args, store)
    if handler := _POST_CATALOG_COMMANDS.get(args.command):
        return handler(args)
    raise ValueError(f"unknown command: {args.command}")


def _merge_command_handlers(
    *groups: Mapping[str, _Handler],
) -> dict[str, _Handler]:
    """Merge same-phase command registries without accepting duplicate owners.

    Args:
        groups: Direct-owner handler mappings for one initialization phase.

    Returns:
        Combined handler registry.

    Raises:
        RuntimeError: If two owners register the same command in this phase.
    """

    handlers: dict[str, _Handler] = {}
    for group in groups:
        duplicate_commands = handlers.keys() & group.keys()
        if duplicate_commands:
            duplicate = ", ".join(sorted(duplicate_commands))
            raise RuntimeError(f"duplicate map-ingestion CLI command owner: {duplicate}")
        handlers.update(group)
    return handlers


_EARLY_COMMANDS = dict(_derivative_commands.EARLY_COMMANDS)
_LIVE_SOURCE_COMMANDS = dict(_reference_commands.LIVE_SOURCE_COMMANDS)
_CATALOG_COMMANDS: dict[str, _CatalogCommandHandler] = _merge_command_handlers(
    _dataset_commands.CATALOG_COMMANDS,
    _catalog_report_commands.CATALOG_COMMANDS,
)
_POST_CATALOG_COMMANDS = _merge_command_handlers(
    _sorted_media_commands.POST_CATALOG_COMMANDS,
    _unsorted_intake_commands.POST_CATALOG_COMMANDS,
    _intake_workflow_commands.POST_CATALOG_COMMANDS,
    _derivative_commands.POST_CATALOG_COMMANDS,
)


__all__ = ["run_command"]
