"""Share command-line dispatch for repository path validators."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path


def run_path_validation_command(
    argv: Sequence[str] | None = None,
    *,
    description: str | None,
    validator: Callable[[Path], None],
) -> int:
    """Parse one or more paths and validate them in command-line order.

    Validator exceptions intentionally propagate so the calling lint command retains its
    parser-specific diagnostic and nonzero exit status.

    Args:
        argv: Optional argument vector for tests and embedded callers.
        description: Help text describing the concrete validation command.
        validator: Path-specific validation operation.

    Returns:
        Zero after every supplied path validates successfully.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    for path in args.paths:
        validator(path)
    return 0


__all__ = ["run_path_validation_command"]
