"""Write rendered local-storage alignment scripts for approved review-action moves.

``review_action_alignment`` owns approval-manifest parsing and plan artifacts;
``review_action_alignment_shell`` owns deterministic Bash rendering; this module owns only
filesystem output and executable permissions. Generated scripts remain dry-run by default and
record conflicts instead of overwriting an existing destination.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import map.ingestion.review_action_alignment_shell as _alignment_shell


def write_alignment_shell_script(
    path: Path,
    moves: Sequence[Mapping[str, Any]],
) -> None:
    """Write a rendered local media-alignment script and make it executable.

    Args:
        path: Destination path for the generated shell script.
        moves: Approved move records containing source and destination relative paths.

    Raises:
        OSError: If the parent directory or generated script cannot be written or changed.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    script_text = _alignment_shell.render_alignment_shell_script(moves)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text)
    path.chmod(0o755)


__all__ = ["write_alignment_shell_script"]
