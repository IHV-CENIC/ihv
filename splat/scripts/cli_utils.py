"""Shared helpers for package-based splat Python CLI entrypoints."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence


def run_cli(
    build_parser: Callable[[], argparse.ArgumentParser],
    run_with_args: Callable[[argparse.Namespace], int],
    argv: Sequence[str] | None = None,
) -> int:
    """Parse CLI args with a caller-supplied parser and run the handler.

    Args:
        build_parser: Callback that constructs the CLI parser.
        run_with_args: Callback that executes the parsed CLI logic.
        argv: Optional argument vector excluding the program name.

    Returns:
        The exit status returned by ``run_with_args``.
    """
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    return run_with_args(args)


def prefixed_stderr_logger(prefix: str) -> Callable[[str], None]:
    """Build a stderr logger that prefixes each message.

    Args:
        prefix: Prefix label to show in square brackets.

    Returns:
        A callable that logs one message to stderr.
    """

    def log(message: str) -> None:
        """Write one prefixed log message to stderr."""
        print(f"[{prefix}] {message}", file=sys.stderr)

    return log


__all__ = ["prefixed_stderr_logger", "run_cli"]
