"""Persist recovery reports through their fixed temporary report paths.

Recovery commands serialize writes to each report. Their temporary files remain available
if replacement fails. JSON encoding belongs to ``common.io.json_helpers``.
"""

from pathlib import Path
from typing import Any

from common.io.json_helpers import write_json


def write_recovery_report(
    path: Path, payload: dict[str, Any], *, create_parents: bool = True
) -> None:
    """Replace a sorted JSON report through its adjacent ``.tmp`` file.

    Args:
        path: Destination report path. Only one writer can use this path at a time.
        payload: JSON report content.
        create_parents: Create missing parent directories before serialization when true.

    Raises:
        OSError: If directory creation, writing, or replacement fails.
        TypeError: If the report contains a value that JSON cannot encode.
        ValueError: If the report contains a circular reference.

    Side Effects:
        Write newline-terminated UTF-8 JSON with sorted keys and two-space indentation.
        Append ``.tmp`` to the destination suffix before replacing the report.
        Keep the temporary file if writing or replacement fails.
    """

    temporary = path.with_suffix(path.suffix + ".tmp")
    write_json(temporary, payload, create_parents=create_parents, sort_keys=True)
    temporary.replace(path)
