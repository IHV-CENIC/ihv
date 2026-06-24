"""Plan local sorted-storage moves against S3 inventory entries."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import shutil
from typing import Iterable, Sequence

from align_local_sorted_to_s3_inventory import (
    ObjectEntry,
    PrefixMove,
)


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
        local_root: Local `BLOCKS` folder used to resolve source and destination paths.
        local_entries: Local file entries relative to `local_root`.
        prefix_moves: Applied sorted-prefix moves loaded from a correction report.

    Returns:
        Move plans for local files whose relative paths still live under a moved source prefix.
    """

    ordered_moves = sorted(
        prefix_moves,
        key=lambda item: len(PurePosixPath(item.source_prefix).parts),
        reverse=True,
    )
    plans: list[MovePlan] = []
    for local in local_entries:
        prefix_move = matching_prefix_move(local.relative_path, ordered_moves)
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


def matching_prefix_move(
    relative_path: str,
    prefix_moves: Sequence[PrefixMove],
) -> PrefixMove | None:
    """Return the deepest matching prefix move for a relative local path.

    Args:
        relative_path: Local file path relative to the sorted `BLOCKS` root.
        prefix_moves: Prefix moves ordered from most specific to least specific.

    Returns:
        The first source prefix that contains `relative_path`, or `None` when no move applies.
    """

    for prefix_move in prefix_moves:
        source = prefix_move.source_prefix
        if relative_path == source or relative_path.startswith(source + "/"):
            return prefix_move
    return None


def plan_local_alignment(
    local_root: Path,
    local_entries: Sequence[ObjectEntry],
    s3_entries: Sequence[ObjectEntry],
) -> list[MovePlan]:
    """Plan local moves by comparing the local tree with the canonical S3 inventory.

    Args:
        local_root: Local `BLOCKS` folder used to resolve source and destination paths.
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
        local_root: Local `BLOCKS` folder for resolving the target path.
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


def choose_target(
    local: ObjectEntry,
    by_name_size: dict[tuple[str, int], list[ObjectEntry]],
    by_name: dict[str, list[ObjectEntry]],
) -> ObjectEntry | None:
    """Choose the best S3 destination candidate for one local file entry.

    Args:
        local: Local file entry to match.
        by_name_size: S3 candidates indexed by filename and size.
        by_name: S3 candidates indexed by filename only.

    Returns:
        The unique best candidate, or `None` when candidates are missing or ambiguous.
    """

    candidates = by_name_size.get((local.name, local.size), [])
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        name_matches = by_name.get(local.name, [])
        if len(name_matches) == 1:
            return name_matches[0]
        candidates = name_matches
    if not candidates:
        return None
    scored = [
        (common_suffix_score(local.relative_path, candidate.relative_path), candidate)
        for candidate in candidates
    ]
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored or scored[0][0] == 0:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]


def normalize_path(path: str) -> str:
    """Return a case-normalized POSIX path for stable local/S3 comparison.

    Args:
        path: Relative POSIX path to normalize.

    Returns:
        A normalized path suitable for exact-match lookup.
    """

    return "/".join(normalize_segment(part) for part in PurePosixPath(path).parts)


def normalize_segment(value: str) -> str:
    """Normalize one path segment for sorted-media matching.

    Args:
        value: One POSIX path segment.

    Returns:
        A case-folded segment. Known media-type folders intentionally normalize to lowercase.
    """

    return value.casefold()


def common_suffix_score(left: str, right: str) -> int:
    """Count matching normalized path segments from the right-hand side.

    Args:
        left: First relative POSIX path.
        right: Second relative POSIX path.

    Returns:
        Number of trailing path segments that match after normalization.
    """

    left_parts = [normalize_segment(part) for part in PurePosixPath(left).parts]
    right_parts = [normalize_segment(part) for part in PurePosixPath(right).parts]
    score = 0
    for left_part, right_part in zip(
        reversed(left_parts),
        reversed(right_parts),
        strict=False,
    ):
        if left_part != right_part:
            break
        score += 1
    return score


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


def apply_plans(plans: Sequence[MovePlan], *, remove_duplicates: bool) -> None:
    """Apply move plans to the local filesystem.

    Args:
        plans: Alignment plans to execute.
        remove_duplicates: Whether duplicate sources with existing same-sized destinations
            should be deleted.
    """

    for plan in plans:
        if plan.action == "move" and plan.destination is not None:
            move_file(plan.source, plan.destination)
        elif plan.action == "duplicate" and remove_duplicates:
            plan.source.unlink()


def move_file(source: Path, destination: Path) -> None:
    """Move one local source file to its destination, handling case-only renames.

    Args:
        source: Existing local file path.
        destination: Target local file path.

    Raises:
        FileExistsError: If the temporary path for a case-only rename already exists.
    """

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and same_existing_file(source, destination):
        temporary = source.with_name(source.name + ".ihv-align-tmp")
        if temporary.exists():
            raise FileExistsError(f"temporary rename path already exists: {temporary}")
        shutil.move(str(source), str(temporary))
        shutil.move(str(temporary), str(destination))
        return
    shutil.move(str(source), str(destination))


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


def prune_empty_dirs(root: Path) -> None:
    """Remove empty directories below a local root.

    Args:
        root: Directory tree to prune after alignment moves.
    """

    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass
