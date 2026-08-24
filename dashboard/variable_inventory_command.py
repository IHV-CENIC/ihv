"""Run redacted variable-inventory commands through one output contract."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError

from scripts.json_helpers import write_json


VariableInventoryCollector = Callable[[argparse.Namespace], dict[str, Any]]
VariableInventoryRenderer = Callable[[dict[str, Any]], str]


def run_variable_inventory_cli(
    parser: argparse.ArgumentParser,
    collector: VariableInventoryCollector,
    renderer: VariableInventoryRenderer,
    *,
    failure_label: str,
    argv: Sequence[str] | None = None,
) -> int:
    """Collect and render one service-specific variable inventory.

    The caller-owned parser supplies service arguments. This owner adds the shared JSON and
    Markdown destinations, handles expected collection failures, and preserves stdout output
    when no Markdown path is requested.

    Args:
        parser: Parser already configured with service-specific arguments.
        collector: Inventory collector accepting the parsed command arguments.
        renderer: Markdown renderer accepting the collected redacted payload.
        failure_label: Command name included in operational error messages.
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after successful collection and rendering, or one after a handled collection
        failure.
    """

    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--variables-output", type=Path)
    args = parser.parse_args(argv)

    try:
        inventory = collector(args)
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"{failure_label} failed: {error}", file=sys.stderr)
        return 1

    if args.json_output:
        write_json(args.json_output, inventory)
    rendered = renderer(inventory)
    if args.variables_output:
        args.variables_output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


__all__ = ["run_variable_inventory_cli"]
