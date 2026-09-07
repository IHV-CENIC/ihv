"""Run GIS sensor-sheet commands through one source and failure contract.

Sensor-sheet enrichment and device/block mapping retain their independent source composition,
projection, and output behavior. This module owns their common source arguments, maintained
path defaults, handled source failures, and process-style exit status.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from typing import Protocol

from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SENSOR_CSV = REPO_ROOT / "GIS" / "IHV Sensors.csv"
DEFAULT_THINGSBOARD_CONFIG = REPO_ROOT / THINGSBOARD_CREDENTIALS_PATH

SensorSheetOperation = Callable[[argparse.Namespace], None]


class SensorSheetCommand(Protocol):
    """Callable command with optional command-line arguments."""

    def __call__(self, argv: Sequence[str] | None = None) -> int:
        """Run with supplied arguments or the process command line."""
        ...


_SENSOR_SHEET_COMMAND_ERRORS = (HTTPError, URLError, OSError, ValueError)


def build_sensor_sheet_command(
    operation: SensorSheetOperation,
    *,
    default_output: Path,
    failure_label: str,
    default_inventory: Path | None = None,
) -> SensorSheetCommand:
    """Build a GIS command with shared sensor-sheet and ThingsBoard options.

    Args:
        operation: Command-specific operation accepting the parsed arguments.
        default_output: Command-specific output path used when ``--output`` is omitted.
        failure_label: Operator-facing command name placed before handled failures.
        default_inventory: Optional authoritative inventory workbook exposed as
            ``--inventory`` between the shared CSV and ThingsBoard arguments.

    Returns:
        A command accepting optional arguments and returning zero after success or one after a
        handled HTTP, filesystem, or validation failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DEFAULT_SENSOR_CSV)
    if default_inventory is not None:
        parser.add_argument("--inventory", type=Path, default=default_inventory)
    parser.add_argument("--config", type=Path, default=DEFAULT_THINGSBOARD_CONFIG)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--output", type=Path, default=default_output)

    def run_sensor_sheet_command(argv: Sequence[str] | None = None) -> int:
        """Parse arguments, run the command operation, and map expected failures.

        Args:
            argv: Optional arguments excluding the executable name.

        Returns:
            Zero after success or one after reporting an expected source or validation error.
        """

        args = parser.parse_args(argv)
        try:
            operation(args)
        except _SENSOR_SHEET_COMMAND_ERRORS as error:
            print(f"{failure_label} failed: {error}", file=sys.stderr)
            return 1
        return 0

    return run_sensor_sheet_command


__all__ = [
    "DEFAULT_SENSOR_CSV",
    "DEFAULT_THINGSBOARD_CONFIG",
    "REPO_ROOT",
    "SensorSheetCommand",
    "SensorSheetOperation",
    "build_sensor_sheet_command",
]
