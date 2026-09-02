"""Run ElementTree-based KMZ commands through one complete CLI lifecycle."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, TypeVar


ResultT = TypeVar("ResultT")
_EXPECTED_KMZ_COMMAND_ERRORS = (OSError, ValueError, zipfile.BadZipFile, ET.ParseError)


def run_kmz_cli(
    operation: Callable[..., ResultT],
    argv: Sequence[str] | None = None,
    *,
    default_input: Path,
    default_output: Path | None,
    failure_prefix: str,
    success_lines: Callable[[ResultT, Path], Iterable[str]],
    description: str | None = None,
    configure_parser: Callable[[argparse.ArgumentParser], object] | None = None,
    operation_kwargs: Callable[[argparse.Namespace], Mapping[str, Any]] | None = None,
    failure_to_stderr: bool = True,
) -> int:
    """Parse, execute, and report one ElementTree-based KMZ command.

    Args:
        operation: Archive operation accepting input and output paths followed by any resolved
            command-specific keyword arguments.
        argv: Optional command arguments. Process arguments are used when omitted.
        default_input: Default source archive path.
        default_output: Default destination archive path, or ``None`` when the command
            should rewrite its selected input path.
        failure_prefix: Operator-facing context placed before an expected failure.
        success_lines: Renderer for ordered, command-specific success messages. It receives
            the operation result and resolved output path.
        description: Optional command-specific help text.
        configure_parser: Optional callback that registers command-specific arguments after
            the shared input and output paths. Its return value is ignored.
        operation_kwargs: Optional resolver for command-specific operation keyword arguments.
        failure_to_stderr: Whether expected failures use stderr instead of stdout.

    Returns:
        Zero after a successful operation, or one after an expected filesystem, archive,
        validation, or XML parsing failure.

    Raises:
        Exception: Unexpected operation or reporting failures propagate to the caller.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", type=Path, default=default_input)
    parser.add_argument("--output", type=Path, default=default_output)
    if configure_parser is not None:
        configure_parser(parser)
    args = parser.parse_args(argv)
    output_path = args.output or args.input
    kwargs = dict(operation_kwargs(args)) if operation_kwargs is not None else {}

    try:
        result = operation(args.input, output_path, **kwargs)
    except _EXPECTED_KMZ_COMMAND_ERRORS as exc:
        stream = sys.stderr if failure_to_stderr else sys.stdout
        print(f"{failure_prefix}: {exc}", file=stream)
        return 1

    for line in success_lines(result, output_path):
        print(line)
    return 0


__all__ = ["run_kmz_cli"]
