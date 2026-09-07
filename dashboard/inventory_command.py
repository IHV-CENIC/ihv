"""Run dashboard inventory commands through one collection and output contract.

InfluxDB and ThingsBoard commands retain their service-specific credentials, arguments,
collectors, summaries, and Markdown renderers. This module owns their shared configuration
argument, parsing, expected collection failures, canonical JSON writes, and output dispatch.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
import sys
from typing import Any, Protocol
from urllib.error import HTTPError, URLError

from scripts.json_helpers import write_json


Inventory = dict[str, Any]
InventoryCollector = Callable[[argparse.Namespace], Inventory]
InventorySummaryPrinter = Callable[[Inventory], None]
InventoryMarkdownRenderer = Callable[[Inventory], str]


class InventoryCommand(Protocol):
    """Accept explicit arguments or use the process arguments when omitted."""

    def __call__(self, argv: Sequence[str] | None = None) -> int:
        """Run the inventory command and return its exit status."""
        ...


def add_inventory_config_argument(
    parser: argparse.ArgumentParser,
    *,
    default: Path,
) -> None:
    """Add the shared credentials-path argument to an inventory parser.

    Args:
        parser: Caller-owned parser receiving the ``--config`` option.
        default: Service-specific credentials path used when the option is omitted.
    """

    parser.add_argument("--config", default=default, type=Path)


def _collect_inventory(
    parser: argparse.ArgumentParser,
    collector: InventoryCollector,
    *,
    failure_label: str,
    argv: Sequence[str] | None,
) -> tuple[argparse.Namespace, Inventory] | None:
    """Parse arguments and collect one inventory with expected failure reporting.

    Args:
        parser: Fully configured service parser.
        collector: Service-specific inventory collector accepting parsed arguments.
        failure_label: Command name included in operational error messages.
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Parsed arguments and the collected inventory, or ``None`` after reporting a handled
        collection failure.
    """

    args = parser.parse_args(argv)
    try:
        inventory = collector(args)
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"{failure_label} failed: {error}", file=sys.stderr)
        return None
    return args, inventory


def build_summary_inventory_command(
    parser: argparse.ArgumentParser,
    collector: InventoryCollector,
    summary_printer: InventorySummaryPrinter,
    *,
    failure_label: str,
) -> InventoryCommand:
    """Build a command that summarizes and optionally persists a service inventory.

    The caller-owned parser supplies service arguments. This owner adds the optional JSON
    destination and preserves the existing stdout summary contract.

    Args:
        parser: Parser already configured with service-specific arguments.
        collector: Inventory collector accepting the parsed command arguments.
        summary_printer: Human-readable inventory summary writer.
        failure_label: Command name included in operational error messages.

    Returns:
        A command accepting optional arguments and returning zero after success or one after a
        handled collection failure.
    """

    parser.add_argument("--output", type=Path)

    def run_summary_command(argv: Sequence[str] | None = None) -> int:
        """Run the configured summary inventory command."""

        collected = _collect_inventory(
            parser,
            collector,
            failure_label=failure_label,
            argv=argv,
        )
        if collected is None:
            return 1
        args, inventory = collected

        summary_printer(inventory)
        if args.output:
            write_json(args.output, inventory)
        return 0

    return run_summary_command


def build_variable_inventory_command(
    parser: argparse.ArgumentParser,
    collector: InventoryCollector,
    renderer: InventoryMarkdownRenderer,
    *,
    failure_label: str,
) -> InventoryCommand:
    """Build a command that collects and renders a service variable inventory.

    The caller-owned parser supplies service arguments. This owner adds the shared JSON and
    Markdown destinations and preserves stdout output when no Markdown path is requested.

    Args:
        parser: Parser already configured with service-specific arguments.
        collector: Inventory collector accepting the parsed command arguments.
        renderer: Markdown renderer accepting the collected redacted payload.
        failure_label: Command name included in operational error messages.

    Returns:
        A command accepting optional arguments and returning zero after success or one after a
        handled collection failure.
    """

    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--variables-output", type=Path)

    def run_variable_command(argv: Sequence[str] | None = None) -> int:
        """Run the configured variable inventory command."""

        collected = _collect_inventory(
            parser,
            collector,
            failure_label=failure_label,
            argv=argv,
        )
        if collected is None:
            return 1
        args, inventory = collected

        if args.json_output:
            write_json(args.json_output, inventory)
        rendered = renderer(inventory)
        if args.variables_output:
            args.variables_output.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0

    return run_variable_command


__all__ = [
    "add_inventory_config_argument",
    "build_summary_inventory_command",
    "build_variable_inventory_command",
]
