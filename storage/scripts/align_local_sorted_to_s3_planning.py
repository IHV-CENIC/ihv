"""Plan local sorted-storage targets against S3 inventory and applied prefix moves."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .align_local_sorted_to_s3_contracts import MovePlan as _MovePlan
from .align_local_sorted_to_s3_execution import same_existing_file as _same_existing_file
from .align_local_sorted_to_s3_inventory import ObjectEntry as _ObjectEntry
from .align_local_sorted_to_s3_matching import (
    choose_target as _choose_target,
    matching_prefix_move as _matching_prefix_move,
    normalize_path as _normalize_path,
)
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


def plan_local_alignment(
    local_root: Path,
    local_entries: Sequence[_ObjectEntry],
    s3_entries: Sequence[_ObjectEntry],
) -> list[_MovePlan]:
    """Plan local moves by comparing the local tree with the canonical S3 inventory.

    Args:
        local_root: Local `SORTED` folder used to resolve source and destination paths.
        local_entries: Local files relative to `local_root`.
        s3_entries: Canonical S3 objects relative to the sorted S3 root.

    Returns:
        One plan per local entry describing whether to keep, move, delete as a duplicate, or
        leave unmatched for manual review.
    """

    exact_s3 = {_normalize_path(entry.relative_path): entry for entry in s3_entries}
    by_name_size: dict[tuple[str, int], list[_ObjectEntry]] = {}
    by_name: dict[str, list[_ObjectEntry]] = {}
    for entry in s3_entries:
        by_name_size.setdefault((entry.name, entry.size), []).append(entry)
        by_name.setdefault(entry.name, []).append(entry)

    plans: list[_MovePlan] = []
    for local in local_entries:
        source = local_root / local.relative_path
        normalized = _normalize_path(local.relative_path)
        exact = exact_s3.get(normalized)
        if exact and exact.size == local.size:
            if local.relative_path == exact.relative_path:
                plans.append(
                    _MovePlan(
                        "keep", source, source, "already matches S3", exact.relative_path
                    )
                )
            else:
                plans.append(
                    _target_path_plan(
                        local_root,
                        source,
                        local.size,
                        exact,
                        "matched canonical S3 path after case normalization",
                    )
                )
            continue
        target = _choose_target(local, by_name_size, by_name)
        if target is None:
            plans.append(_MovePlan("unmatched", source, None, "no unique S3 target"))
            continue
        plans.append(
            _target_path_plan(
                local_root,
                source,
                local.size,
                target,
                "matched by S3 filename and size",
            )
        )
    return plans


def _target_path_plan(
    local_root: Path,
    source: Path,
    source_size: int,
    target: _ObjectEntry,
    reason: str,
) -> _MovePlan:
    """Build a move/keep/conflict plan for one matched target object.

    Args:
        local_root: Local `SORTED` folder for resolving the target path.
        source: Current local source path.
        source_size: Current local file size in bytes.
        target: Matched S3 object that provides the canonical relative destination.
        reason: Human-readable reason attached to a move plan.

    Returns:
        A move plan describing the next action for the local source file.
    """

    destination = local_root / target.relative_path
    if str(source) == str(destination):
        return _MovePlan(
            "keep",
            source,
            destination,
            "already matches S3",
            target.relative_path,
        )
    if destination.exists():
        if _same_existing_file(source, destination):
            return _MovePlan(
                "move",
                source,
                destination,
                "case-only path normalization",
                target.relative_path,
            )
        destination_size = destination.stat().st_size
        if destination_size == source_size:
            return _MovePlan(
                "duplicate",
                source,
                destination,
                "destination exists with same size",
                target.relative_path,
            )
        return _MovePlan(
            "conflict",
            source,
            destination,
            "destination exists with different size",
            target.relative_path,
        )
    return _MovePlan("move", source, destination, reason, target.relative_path)


__all__ = ["plan_local_alignment", "plan_prefix_alignment"]
