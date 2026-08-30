"""Run ElementTree-based KMZ commands through one terminal lifecycle."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TypeVar


ResultT = TypeVar("ResultT")
KMZ_COMMAND_ERRORS = (OSError, ValueError, zipfile.BadZipFile, ET.ParseError)


def build_kmz_argument_parser(
    *,
    default_input: Path,
    default_output: Path | None,
    description: str | None = None,
) -> argparse.ArgumentParser:
    """Build a KMZ command parser with the common input and output paths.

    Args:
        default_input: Default source archive path.
        default_output: Default destination archive path, or ``None`` when the command
            resolves an omitted output from its input path.
        description: Optional command-specific help text.

    Returns:
        Parser ready for command-specific arguments and final parsing.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", type=Path, default=default_input)
    parser.add_argument("--output", type=Path, default=default_output)
    return parser


def run_kmz_command(
    operation: Callable[[], ResultT],
    *,
    failure_prefix: str,
    success_lines: Callable[[ResultT], Iterable[str]],
    failure_to_stderr: bool = True,
) -> int:
    """Run one KMZ operation and emit its command-specific terminal report.

    Args:
        operation: Deferred archive rewrite that returns the command-specific result.
        failure_prefix: Operator-facing context placed before an expected failure.
        success_lines: Renderer for ordered, command-specific success messages.
        failure_to_stderr: Whether expected failures use stderr instead of stdout.

    Returns:
        Zero after a successful operation, or one after an expected filesystem, archive,
        validation, or XML parsing failure.
    """
    try:
        result = operation()
    except KMZ_COMMAND_ERRORS as exc:
        stream = sys.stderr if failure_to_stderr else sys.stdout
        print(f"{failure_prefix}: {exc}", file=stream)
        return 1

    for line in success_lines(result):
        print(line)
    return 0
