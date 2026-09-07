"""Run ThingsBoard dashboard mutations through one command lifecycle.

Import and rename commands retain their title policy, mutation operation, result shape,
identity safeguards, and exact operator text. This module owns their shared command arguments,
HTTP-aware failure reporting, result-line emission, and optional canonical JSON output.
"""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable, Sequence as _Sequence
from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path
import sys as _sys
from urllib.error import HTTPError as _HTTPError, URLError as _URLError
from typing import Any as _Any, Protocol

from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH as _THINGSBOARD_CREDENTIALS_PATH,
)
from scripts.json_helpers import write_json as _write_json


@_dataclass(frozen=True)
class DashboardCommandResult:
    """Pair a JSON-serializable mutation result with exact operator output lines.

    Attributes:
        payload: Command-specific result written when ``--output`` is supplied.
        output_lines: Command-specific lines emitted to standard output after success.
    """

    payload: _Any
    output_lines: tuple[str, ...]


_DashboardOperation = _Callable[[_argparse.Namespace], DashboardCommandResult]


class DashboardCommand(Protocol):
    """Callable command with optional command-line arguments."""

    def __call__(self, argv: _Sequence[str] | None = None) -> int:
        """Run with supplied arguments or the process command line."""
        ...


def build_dashboard_command(
    parser: _argparse.ArgumentParser,
    operation: _DashboardOperation,
    *,
    failure_label: str,
    replace_layout_help: str | None = None,
) -> DashboardCommand:
    """Build a dashboard mutation command with shared arguments and failure mapping.

    The caller-owned parser supplies policy-specific arguments. This owner adds the common
    credentials, page-size, live-layout, and JSON-output flags, then runs the supplied mutation
    operation through the shared ThingsBoard dashboard error and output contract.

    Args:
        parser: Parser already configured with mutation-specific arguments.
        operation: Import- or replacement-specific operation consuming parsed arguments.
        failure_label: Exact command label prefixed to handled operational errors.
        replace_layout_help: Optional command-specific explanation for ``--replace-layout``.

    Returns:
        Command accepting optional arguments and returning zero after success or one after a
        handled dashboard operation failure.

    Raises:
        OSError: If successful result output cannot be written.
        TypeError: If the successful result is not JSON serializable.
    """

    parser.add_argument(
        "--config",
        default=_THINGSBOARD_CREDENTIALS_PATH,
        type=_Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument(
        "--replace-layout",
        action="store_true",
        help=replace_layout_help,
    )
    parser.add_argument("--output", type=_Path)

    def run_dashboard_command(argv: _Sequence[str] | None = None) -> int:
        """Run the configured dashboard mutation command.

        Args:
            argv: Optional command arguments. Process arguments are used when omitted.

        Returns:
            Zero after success or one after a handled dashboard operation failure.

        Raises:
            OSError: If successful result output cannot be written.
            TypeError: If the successful result is not JSON serializable.
        """

        args = parser.parse_args(argv)
        try:
            result = operation(args)
        except _HTTPError as error:
            with error:
                body = error.read().decode("utf-8", errors="replace").strip()
            suffix = f" body={body}" if body else ""
            print(
                f"{failure_label} failed: HTTP {error.code}: {error.reason}{suffix}",
                file=_sys.stderr,
            )
            return 1
        except (_URLError, OSError, ValueError) as error:
            print(f"{failure_label} failed: {error}", file=_sys.stderr)
            return 1

        for line in result.output_lines:
            print(line)
        if args.output:
            _write_json(args.output, result.payload)
        return 0

    return run_dashboard_command


__all__ = ["DashboardCommandResult", "build_dashboard_command"]
