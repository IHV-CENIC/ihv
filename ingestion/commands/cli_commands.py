"""Dispatch map-ingestion commands through direct command-family owners.

The process entrypoint owns parsing and JSON rendering. This composition root preserves the
established initialization phases while catalog, intake, derivative, and live-reference owners
define the individual command adapters.
"""

from __future__ import annotations

import argparse
from typing import Any

import ingestion.catalog.catalog_backends as _catalog_backends
import ingestion.commands.cli_command_registry as _command_registry
from ingestion.commands.cli_command_specs import CatalogCommand, DirectCommand


def run_command(args: argparse.Namespace) -> dict[str, Any]:
    """Run one parsed ingestion command through its registered direct owner.

    Commands that historically bypassed generic catalog initialization still do so. Every
    remaining command initializes the configured catalog before dispatch, including report and
    scanner commands that do not consume the resulting store, preserving the established CLI
    startup and validation contract.

    Args:
        args: Parsed command-line arguments from
            :func:`ingestion.commands.cli_parser.build_parser`.

    Returns:
        JSON-serializable result payload from the selected command owner.

    Raises:
        ValueError: If ``args.command`` does not name a registered command.
    """

    command = _command_registry.COMMANDS.get(args.command)
    if isinstance(command, DirectCommand) and not command.requires_catalog:
        return command.run(args)

    store = _catalog_backends.catalog_store_from_settings(
        store_kind=args.store_kind,
        store_root=args.store_root,
    )
    if isinstance(command, CatalogCommand):
        return command.run(args, store)
    if command is not None:
        return command.run(args)
    raise ValueError(f"unknown command: {args.command}")


__all__ = ["run_command"]
