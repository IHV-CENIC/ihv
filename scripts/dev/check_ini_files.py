"""Validate maintained INI-style configuration files with the standard parser."""

from __future__ import annotations

import argparse
from configparser import ConfigParser
from pathlib import Path
from typing import Sequence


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

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    for path in args.paths:
        validate_ini_file(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
