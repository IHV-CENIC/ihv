"""Own local candidate discovery and verified duplicate holds for unsorted reconciliation.

Processed-source execution asks this direct filesystem owner for current and historical local
copies. After a canonical destination is established, the same owner moves only historical
copies whose bytes still match that destination into the holding folder. It never deletes them.
"""

from __future__ import annotations

from collections.abc import Callable as _Callable
from collections.abc import Sequence as _Sequence
from pathlib import Path as _Path

from storage.scripts.preupload.local_files import same_file_contents as _same_file_contents
from storage.scripts.preupload.preupload_reconcile_local import MoveResult as _MoveResult
from storage.scripts.preupload.preupload_reconcile_local import (
    hold_local_duplicate as _hold_local_duplicate,
)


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


def hold_identical_quarantine_duplicates(
    candidates: _Sequence[_Path],
    destination: _Path,
    hold_path_for: _Callable[[_Path], _Path],
) -> list[_MoveResult]:
    """Hold historical candidate files whose bytes match canonical storage.

    Args:
        candidates: Current and historical source paths that may still exist.
        destination: Established canonical destination used for byte comparison.
        hold_path_for: Mapping from one candidate to its holding path.

    Returns:
        Ordered audit rows for every verified duplicate that the run tried to hold.
    """

    rows: list[_MoveResult] = []
    for candidate in candidates:
        if candidate.exists() and _same_file_contents(candidate, destination):
            rows.append(
                _hold_local_duplicate(
                    candidate,
                    destination,
                    hold_path=hold_path_for(candidate),
                    dry_run=False,
                    reason=(
                        "historical quarantine copy is byte-identical to canonical storage"
                    ),
                )
            )
    return rows


__all__ = ["hold_identical_quarantine_duplicates", "local_reconcile_candidates"]
