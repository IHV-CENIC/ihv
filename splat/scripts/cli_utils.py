"""Shared helpers for standalone splat Python CLI entrypoints."""

from __future__ import annotations

import argparse
import subprocess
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
        print(f"[{prefix}] {message}", file=sys.stderr)

    return log


def run_logged_subprocess(
    cmd: list[str],
    *,
    error_message: str,
    logger: Callable[[str], None],
    error_level: str = "ERROR",
    log_command: bool = False,
) -> subprocess.CompletedProcess[str] | None:
    """Run a subprocess with captured text output and consistent error logging.

    Args:
        cmd: Command vector to execute.
        error_message: Message to emit when the command fails.
        logger: Logger used for command and error output.
        error_level: Log prefix used for failures.
        log_command: Whether to emit the rendered command before execution.

    Returns:
        The completed process on success, otherwise ``None``.
    """
    if log_command:
        logger(f"Command: {' '.join(cmd)}")

    try:
        return subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        logger(f"{error_level}: {error_message}")
        if exc.stderr:
            logger(f"stderr: {exc.stderr}")
        return None


__all__ = ["prefixed_stderr_logger", "run_cli", "run_logged_subprocess"]
