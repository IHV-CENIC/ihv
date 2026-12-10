"""Plan local sorted-storage moves from applied S3 prefix moves."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .align_local_sorted_to_s3_contracts import MovePlan as _MovePlan
from .align_local_sorted_to_s3_inventory import ObjectEntry as _ObjectEntry
from .align_local_sorted_to_s3_matching import matching_prefix_move as _matching_prefix_move
from .align_local_sorted_to_s3_report import PrefixMove as _PrefixMove


def plan_prefix_alignment(
    local_root: Path,
    local_entries: Sequence[_ObjectEntry],
    prefix_moves: Sequence[_PrefixMove],
) -> list[_MovePlan]:
    """Plan local moves from applied S3 sorted-prefix corrections.

    Args:
        local_root: Local `SORTED` folder used to resolve source and destination paths.
        local_entries: Local file entries relative to `local_root`.
        prefix_moves: Applied sorted-prefix moves loaded from a correction report.

    Returns:
        Move plans for local files whose relative paths still live under a moved source prefix.
    """

    plans: list[_MovePlan] = []
    for local in local_entries:
        prefix_move = _matching_prefix_move(local.relative_path, prefix_moves)
        if prefix_move is None:
            continue
        suffix = local.relative_path[len(prefix_move.source_prefix) :].lstrip("/")
        destination_relative = "/".join(
            part for part in [prefix_move.destination_prefix, suffix] if part
        )
        if destination_relative == local.relative_path:
            continue
        plans.append(
            _MovePlan(
                "move",
                local_root / local.relative_path,
                local_root / destination_relative,
                "matched by applied S3 sorted-prefix correction",
                destination_relative,
            )
        )
    return plans


__all__ = ["plan_prefix_alignment"]
