"""Plan local sorted-storage moves against S3 inventory entries."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from .align_local_sorted_to_s3_inventory import (
    ObjectEntry,
)
from .align_local_sorted_to_s3_matching import (
    choose_target,
    matching_prefix_move,
    normalize_path,
)
from .align_local_sorted_to_s3_report import PrefixMove


@dataclass(frozen=True)
class MovePlan:
    """One planned action for a local sorted-media file.

    Attributes:
        action: Planned action name, such as `move`, `keep`, `duplicate`, `conflict`, or
            `unmatched`.
        source: Local source path for the current file.
        destination: Local destination path when the action has a target.
        reason: Human-readable explanation written to audit outputs.
        s3_relative_path: Canonical S3-relative target path when the plan was matched to an
            S3 inventory object.
    """

    action: str
    source: Path
    destination: Path | None
    reason: str
    s3_relative_path: str | None = None


def plan_prefix_alignment(
    local_root: Path,
    local_entries: Sequence[ObjectEntry],
    prefix_moves: Sequence[PrefixMove],
) -> list[MovePlan]:
    """Plan local moves from applied S3 sorted-prefix corrections.

    Args:
        local_root: Local `SORTED` folder used to resolve source and destination paths.
        local_entries: Local file entries relative to `local_root`.
        prefix_moves: Applied sorted-prefix moves loaded from a correction report.

    Returns:
        Move plans for local files whose relative paths still live under a moved source prefix.
    """

    plans: list[MovePlan] = []
    for local in local_entries:
        prefix_move = matching_prefix_move(local.relative_path, prefix_moves)
        if prefix_move is None:
            continue
        suffix = local.relative_path[len(prefix_move.source_prefix) :].lstrip("/")
        destination_relative = "/".join(
            part for part in [prefix_move.destination_prefix, suffix] if part
        )
        if destination_relative == local.relative_path:
            continue
        plans.append(
            MovePlan(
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
    local_entries: Sequence[ObjectEntry],
    s3_entries: Sequence[ObjectEntry],
) -> list[MovePlan]:
    """Plan local moves by comparing the local tree with the canonical S3 inventory.

    Args:
        local_root: Local `SORTED` folder used to resolve source and destination paths.
        local_entries: Local files relative to `local_root`.
        s3_entries: Canonical S3 objects relative to the sorted S3 root.

    Returns:
        One plan per local entry describing whether to keep, move, delete as a duplicate, or
        leave unmatched for manual review.
    """

    exact_s3 = {normalize_path(entry.relative_path): entry for entry in s3_entries}
    by_name_size: dict[tuple[str, int], list[ObjectEntry]] = {}
    by_name: dict[str, list[ObjectEntry]] = {}
    for entry in s3_entries:
        by_name_size.setdefault((entry.name, entry.size), []).append(entry)
        by_name.setdefault(entry.name, []).append(entry)

    plans: list[MovePlan] = []
    for local in local_entries:
        source = local_root / local.relative_path
        normalized = normalize_path(local.relative_path)
        exact = exact_s3.get(normalized)
        if exact and exact.size == local.size:
            if local.relative_path == exact.relative_path:
                plans.append(
                    MovePlan("keep", source, source, "already matches S3", exact.relative_path)
                )
            else:
                plans.append(
                    target_path_plan(
                        local_root,
                        source,
                        local.size,
                        exact,
                        "matched canonical S3 path after case normalization",
                    )
                )
            continue
        target = choose_target(local, by_name_size, by_name)
        if target is None:
            plans.append(MovePlan("unmatched", source, None, "no unique S3 target"))
            continue
        plans.append(
            target_path_plan(
                local_root,
                source,
                local.size,
                target,
                "matched by S3 filename and size",
            )
        )
    return plans


def target_path_plan(
    local_root: Path,
    source: Path,
    source_size: int,
    target: ObjectEntry,
    reason: str,
) -> MovePlan:
    """Build a move/keep/conflict plan for one matched target object.

    Args:
        local_root: Local `SORTED` folder for resolving the target path.
        source: Current local source path.
        source_size: Current local file size in bytes.
        target: Matched S3 object that provides the canonical relative destination.
        reason: Human-readable reason attached to a move plan.

    Returns:
        A `MovePlan` describing the next action for the local source file.
    """

    destination = local_root / target.relative_path
    if str(source) == str(destination):
        return MovePlan(
            "keep",
            source,
            destination,
            "already matches S3",
            target.relative_path,
        )
    if destination.exists():
        if same_existing_file(source, destination):
            return MovePlan(
                "move",
                source,
                destination,
                "case-only path normalization",
                target.relative_path,
            )
        destination_size = destination.stat().st_size
        if destination_size == source_size:
            return MovePlan(
                "duplicate",
                source,
                destination,
                "destination exists with same size",
                target.relative_path,
            )
        return MovePlan(
            "conflict",
            source,
            destination,
            "destination exists with different size",
            target.relative_path,
        )
    return MovePlan("move", source, destination, reason, target.relative_path)


def write_plan_csv(path: Path, plans: Sequence[MovePlan]) -> None:
    """Write alignment plans to a CSV audit file.

    Args:
        path: Destination CSV path.
        plans: Alignment plans to serialize.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["action", "source", "destination", "reason", "s3_relative_path"],
        )
        writer.writeheader()
        for plan in plans:
            writer.writerow(
                {
                    "action": plan.action,
                    "source": str(plan.source),
                    "destination": str(plan.destination or ""),
                    "reason": plan.reason,
                    "s3_relative_path": plan.s3_relative_path or "",
                }
            )


def action_counts(plans: Iterable[MovePlan]) -> dict[str, int]:
    """Count planned actions by action name.

    Args:
        plans: Alignment plans to summarize.

    Returns:
        Counts keyed by `MovePlan.action`.
    """

    counts: dict[str, int] = {}
    for plan in plans:
        counts[plan.action] = counts.get(plan.action, 0) + 1
    return counts


def same_existing_file(left: Path, right: Path) -> bool:
    """Return whether two paths refer to the same existing filesystem entry.

    Args:
        left: First path to compare.
        right: Second path to compare.

    Returns:
        `True` when both paths exist and resolve to the same file; otherwise `False`.
    """

    try:
        return left.exists() and right.exists() and left.samefile(right)
    except OSError:
        return False
