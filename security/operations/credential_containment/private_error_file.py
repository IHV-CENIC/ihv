"""Persist captured containment stderr with owner-only file permissions."""

import os
from pathlib import Path


def write_private_error(path: Path, text: str) -> None:
    """Create or truncate an error file, tighten its mode to 0600, and write exact text.

    Existing contents are truncated before permissions are tightened. This is a direct
    write, not an atomic replacement; callers retain their reporting and exit decisions.

    Args:
        path: Error destination whose parent directory already exists.
        text: Captured stderr to write without adding a newline.

    Raises:
        OSError: Opening, changing permissions, or writing the file fails.
    """
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, "w") as error_file:
        error_file.write(text)
