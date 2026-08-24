"""Run redacted ThingsBoard inventory collectors through one command contract."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from scripts.json_helpers import write_json


InventoryCollector = Callable[[Path, int], dict[str, Any]]
InventorySummaryPrinter = Callable[[dict[str, Any]], None]


def run_inventory_cli(
    collector: InventoryCollector,
    summary_printer: InventorySummaryPrinter,
    *,
    failure_label: str,
    argv: Sequence[str] | None = None,
) -> int:
    """Collect, summarize, and optionally persist one ThingsBoard inventory.

    Args:
        collector: Inventory collector accepting a credentials path and page size.
        summary_printer: Human-readable inventory summary writer.
        failure_label: Command name included in operational error messages.
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful collection, or one after a handled operational failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=THINGSBOARD_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    try:
        inventory = collector(args.config, args.page_size)
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"{failure_label} failed: {error}", file=sys.stderr)
        return 1

    summary_printer(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


__all__ = ["run_inventory_cli"]
