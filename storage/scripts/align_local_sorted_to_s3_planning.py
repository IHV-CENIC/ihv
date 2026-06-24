"""Plan local sorted-storage moves against S3 or an applied correction report."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
from typing import Iterable, Sequence


DEFAULT_S3_ROOT = "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
IGNORED_NAMES = {".DS_Store", ".gitkeep"}


@dataclass(frozen=True)
class ObjectEntry:
    """One S3 object or local file entry relative to the sorted BLOCKS root."""

    relative_path: str
    size: int

    @property
    def name(self) -> str:
        return PurePosixPath(self.relative_path).name


@dataclass(frozen=True)
class MovePlan:
    """One local move or skipped local file."""

    action: str
    source: Path
    destination: Path | None
    reason: str
    s3_relative_path: str | None = None


@dataclass(frozen=True)
class PrefixMove:
    """One source-to-destination sorted prefix correction."""

    source_prefix: str
    destination_prefix: str


def resolve_blocks_root(path: Path) -> Path:
    """Accept either `_sorted_data` or `_sorted_data/BLOCKS` and return the BLOCKS root."""

    if path.name == "BLOCKS":
        return path
    blocks = path / "BLOCKS"
    if blocks.is_dir():
        return blocks
    return path


def parse_s3_uri(uri: str) -> tuple[str, str]:
    if not uri.startswith("s3://"):
        raise ValueError(f"expected s3:// URI: {uri}")
    body = uri.removeprefix("s3://")
    bucket, _, prefix = body.partition("/")
    if not bucket:
        raise ValueError(f"missing bucket in S3 URI: {uri}")
    prefix = prefix.strip("/")
    if prefix:
        prefix += "/"
    return bucket, prefix


def list_s3_entries(
    aws_bin: str,
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    profile: str | None,
    include_hidden: bool,
) -> list[ObjectEntry]:
    entries: list[ObjectEntry] = []
    token: str | None = None
    while True:
        command = [
            aws_bin,
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            prefix,
            "--output",
            "json",
        ]
        if endpoint_url:
            command[1:1] = ["--endpoint-url", endpoint_url]
        if profile:
            command[1:1] = ["--profile", profile]
        if token:
            command.extend(["--continuation-token", token])
        payload = json.loads(subprocess.check_output(command, text=True))
        for item in payload.get("Contents", []):
            key = str(item.get("Key") or "")
            if key.endswith("/") or not key.startswith(prefix):
                continue
            relative = key[len(prefix) :]
            size = int(item.get("Size") or 0)
            if should_ignore(relative, include_hidden=include_hidden):
                continue
            entries.append(ObjectEntry(relative, size))
        if not payload.get("IsTruncated"):
            break
        token = payload.get("NextContinuationToken")
        if not token:
            break
    return entries


def list_local_entries(root: Path, *, include_hidden: bool) -> list[ObjectEntry]:
    entries: list[ObjectEntry] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, path.stat().st_size))
    return entries


def load_local_entries(
    root: Path,
    *,
    folder_structure: str | None,
    include_hidden: bool,
) -> list[ObjectEntry]:
    if folder_structure:
        return list_folder_structure_entries(
            Path(folder_structure),
            include_hidden=include_hidden,
        )
    return list_local_entries(root, include_hidden=include_hidden)


def list_folder_structure_entries(path: Path, *, include_hidden: bool) -> list[ObjectEntry]:
    items: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parsed = parse_folder_structure_line(line)
        if parsed is not None:
            items.append(parsed)

    entries: list[ObjectEntry] = []
    stack: list[str] = []
    for index, (depth, name) in enumerate(items):
        if depth == 0:
            stack = []
            continue
        stack = stack[: depth - 1]
        next_depth = items[index + 1][0] if index + 1 < len(items) else 0
        is_directory = next_depth > depth
        relative = "/".join([*stack, name])
        if is_directory:
            stack.append(name)
            continue
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, 0))
    return entries


def parse_folder_structure_line(line: str) -> tuple[int, str] | None:
    if line == ".":
        return 0, "."
    marker = "____"
    marker_index = line.rfind(marker)
    if marker_index < 0:
        return None
    return line[:marker_index].count("|"), line[marker_index + len(marker) :]


def should_ignore(relative_path: str, *, include_hidden: bool) -> bool:
    if include_hidden:
        return False
    name = PurePosixPath(relative_path).name
    return name in IGNORED_NAMES or name.startswith("._")


def load_prefix_moves_from_report(
    report_path: Path,
    *,
    bucket: str,
    root_prefix: str,
) -> list[PrefixMove]:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    prefix_moves: list[PrefixMove] = []
    seen: set[tuple[str, str]] = set()
    for item in payload.get("syncs", []):
        if item.get("status") != "synced":
            continue
        source = s3_uri_to_relative_prefix(
            str(item.get("source_uri") or ""),
            bucket=bucket,
            root_prefix=root_prefix,
        )
        destination = s3_uri_to_relative_prefix(
            str(item.get("destination_uri") or ""),
            bucket=bucket,
            root_prefix=root_prefix,
        )
        if not source or not destination or source == destination:
            continue
        key = (source, destination)
        if key in seen:
            continue
        seen.add(key)
        prefix_moves.append(PrefixMove(source, destination))
    return prefix_moves


def s3_uri_to_relative_prefix(uri: str, *, bucket: str, root_prefix: str) -> str:
    if not uri.startswith("s3://"):
        raise ValueError(f"expected s3:// URI in sync report: {uri}")
    body = uri.removeprefix("s3://")
    uri_bucket, _, key = body.partition("/")
    if uri_bucket != bucket:
        raise ValueError(f"sync report bucket {uri_bucket!r} does not match {bucket!r}")
    if not key.startswith(root_prefix):
        raise ValueError(f"sync report URI is outside sorted root: {uri}")
    return key[len(root_prefix) :].strip("/")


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
