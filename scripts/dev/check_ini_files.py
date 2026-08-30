"""Validate maintained INI-style configuration files with the standard parser."""

from __future__ import annotations

from configparser import ConfigParser
from pathlib import Path
from typing import Sequence

from scripts.dev.path_validation import run_path_validation_command


def validate_ini_file(path: Path) -> None:
    """Parse one INI-style file and reject duplicate or malformed sections.

    Args:
        path: Configuration file to validate.

    Raises:
        configparser.Error: If the file is not valid INI syntax.
        OSError: If the file cannot be read.
    """

    parser = ConfigParser(interpolation=None, strict=True)
    with path.open(encoding="utf-8") as stream:
        parser.read_file(stream, source=str(path))


def main(argv: Sequence[str] | None = None) -> int:
    """Validate every path supplied on the command line.

    Args:
        argv: Optional argument vector for tests and embedded callers.

    Returns:
        Zero after every file parses successfully.
    """

    return run_path_validation_command(
        argv,
        description=__doc__,
        validator=validate_ini_file,
    )


if __name__ == "__main__":
    raise SystemExit(main())
