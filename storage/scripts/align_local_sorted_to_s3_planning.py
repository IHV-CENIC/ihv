"""Plan local sorted-storage moves against S3 inventory entries."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import shutil
from typing import Iterable, Sequence

try:
    from align_local_sorted_to_s3_inventory import (
        ObjectEntry,
        PrefixMove,
    )
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from storage.scripts.align_local_sorted_to_s3_inventory import (
        ObjectEntry,
        PrefixMove,
    )


@dataclass(frozen=True)
class MovePlan:
    """One local move or skipped local file."""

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
    return "/".join(normalize_segment(part) for part in PurePosixPath(path).parts)


def normalize_segment(value: str) -> str:
    lowered = value.casefold()
    if lowered in {"m3m", "mini", "i360"}:
        return lowered
    return lowered


def common_suffix_score(left: str, right: str) -> int:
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
    counts: dict[str, int] = {}
    for plan in plans:
        counts[plan.action] = counts.get(plan.action, 0) + 1
    return counts


def apply_plans(plans: Sequence[MovePlan], *, remove_duplicates: bool) -> None:
    for plan in plans:
        if plan.action == "move" and plan.destination is not None:
            move_file(plan.source, plan.destination)
        elif plan.action == "duplicate" and remove_duplicates:
            plan.source.unlink()


def move_file(source: Path, destination: Path) -> None:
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
    try:
        return left.exists() and right.exists() and left.samefile(right)
    except OSError:
        return False


def prune_empty_dirs(root: Path) -> None:
    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass
