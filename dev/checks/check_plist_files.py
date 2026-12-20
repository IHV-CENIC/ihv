"""Validate maintained property-list templates with the standard plist parser."""

from __future__ import annotations

from functools import partial
from pathlib import Path
import plistlib

from dev.tools.path_validation import (
    run_path_validation_command as _run_path_validation_command,
)


def validate_plist_file(path: Path) -> None:
    """Parse one property-list file unless the working tree deleted it.

    Git still lists a tracked file that a pending change deleted, and that path has nothing
    to check.

    Args:
        path: Property-list file to validate.

    Raises:
        plistlib.InvalidFileException: If the file is not a valid property list.
        ValueError: If a dictionary key has no value.
        xml.parsers.expat.ExpatError: If the XML form is not well formed.
        OSError: If the file exists but cannot be read.
    """

    if not path.exists():
        return
    with path.open("rb") as stream:
        plistlib.load(stream)


main = partial(
    _run_path_validation_command,
    description=__doc__,
    validator=validate_plist_file,
)


if __name__ == "__main__":
    raise SystemExit(main())
