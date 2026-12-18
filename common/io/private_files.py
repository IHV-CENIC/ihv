"""Write and check owner-only files that hold credentials.

The InfluxDB credentials file, the PurpleAir collector environment, and the ChirpStack local
archive environment hold secrets in clear text. Their writers use this module, so each file
is owner-only from its first byte and a reader never sees a partial file. The module needs
only the standard library, so the local archive image and the Mac bundle stage it as one file.
"""

from __future__ import annotations

import os
from pathlib import Path
import tempfile

__all__ = ["require_owner_only", "write_private_text"]


def require_owner_only(path: Path, label: str) -> None:
    """Refuse a credential file that the group or other users can open.

    Args:
        path: Existing file to check.
        label: Name of the file in the error, such as ``"archive environment"``.

    Raises:
        OSError: If the file cannot be read for its mode.
        PermissionError: If any group or other permission bit is set.
    """

    if path.stat().st_mode & 0o077:
        raise PermissionError(f"{label} is not owner-only: {path}")


def write_private_text(path: Path, text: str) -> None:
    """Replace one credential file with ``text``, owner-only from its first byte.

    The text goes to a temporary file in the same folder, which ``mkstemp`` creates with
    mode 0600, and one rename then replaces ``path``. No other user can open the file
    between the write and a mode change, and a reader sees the old or the new file.

    Args:
        path: File to create or replace. Missing parent folders are created.
        text: Full UTF-8 content of the file.

    Raises:
        OSError: If the folder, the temporary file, or the rename fails.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
