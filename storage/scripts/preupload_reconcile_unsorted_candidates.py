"""Own local candidate discovery and verified duplicate cleanup for unsorted reconciliation.

Processed-source execution asks this direct filesystem owner for current and historical local
copies. After a canonical destination is established, the same owner removes only historical
copies whose bytes still match that destination.
"""

from __future__ import annotations

from collections.abc import Sequence as _Sequence
from pathlib import Path as _Path

from .preupload_reconcile_runtime import MoveResult as _MoveResult
from .preupload_reconcile_runtime import (
    remove_local_duplicate as _remove_local_duplicate,
)
from .preupload_reconcile_runtime import same_file_contents as _same_file_contents


def local_reconcile_candidates(
    local_root: _Path,
    quarantine_root: _Path,
    source_relative: _Path,
) -> list[_Path]:
    """Return current and historical local copies for one processed source.

    Args:
        local_root: Current raw-upload root.
        quarantine_root: Root containing timestamped historical quarantines.
        source_relative: Validated source path below both roots.

    Returns:
        Existing file candidates in current-source then timestamped-quarantine order.
    """

    candidates: list[_Path] = []
    source = local_root / source_relative
    if source.exists():
        candidates.append(source)
    if quarantine_root.is_dir():
        pattern = f"*/{source_relative.as_posix()}"
        candidates.extend(
            path
            for path in sorted(quarantine_root.glob(pattern))
            if path.is_file() and path not in candidates
        )
    return candidates


def remove_identical_quarantine_duplicates(
    candidates: _Sequence[_Path],
    destination: _Path,
) -> list[_MoveResult]:
    """Remove historical candidate files whose bytes match canonical storage.

    Args:
        candidates: Current and historical source paths that may still exist.
        destination: Established canonical destination used for byte comparison.

    Returns:
        Ordered audit rows for every verified duplicate that was removed.
    """

    rows: list[_MoveResult] = []
    for candidate in candidates:
        if candidate.exists() and _same_file_contents(candidate, destination):
            rows.append(
                _remove_local_duplicate(
                    candidate,
                    destination,
                    dry_run=False,
                    reason=(
                        "historical quarantine copy is byte-identical to canonical storage"
                    ),
                )
            )
    return rows


__all__ = ["local_reconcile_candidates", "remove_identical_quarantine_duplicates"]
