"""Validate the common CLI inputs before a guarded profile synchronization."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path


def parse_profile_sync_args(
    argv: Sequence[str] | None = None, *, description: str | None = None
) -> argparse.Namespace:
    """Parse profile-sync options and require evidence paths before apply.

    Args:
        argv: Argument sequence, or the current process arguments when omitted.
        description: Calling command's optional help description.

    Returns:
        Parsed options with Path values. Dry runs may omit snapshot and report.

    Raises:
        SystemExit: Help was requested, arguments are invalid, or apply lacks
            a snapshot or report path. No settings or API clients are loaded.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    if args.apply and (args.snapshot is None or args.report is None):
        parser.error("--snapshot and --report are required with --apply")
    return args
