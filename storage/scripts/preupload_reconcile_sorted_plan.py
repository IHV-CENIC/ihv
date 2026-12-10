"""Plan local sorted-prefix moves for the pre-upload reconciler.

This module reads the applied sorted-prefix corrections from a mismatch report, lists the local
sorted files, plans one move for each file under a moved prefix, and writes the plan audit.
``preupload_reconcile_sorted`` runs the plan.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from common.io.json_helpers import load_json_object
from storage.s3.s3_object_metadata import (
    is_ignored_s3_object_path as _is_ignored_s3_object_path,
)
from storage.s3.s3_uri import parse_s3_uri as _parse_s3_uri


@dataclass(frozen=True)
class PrefixMove:
    """One source-to-destination sorted prefix correction."""

    source_prefix: str
    destination_prefix: str


@dataclass(frozen=True)
class ObjectEntry:
    """One local file entry relative to the canonical SORTED root."""

    relative_path: str


PLAN_ACTION = "move"


@dataclass(frozen=True)
class MovePlan:
    """Describe one planned move of a local sorted-media file.

    Attributes:
        source: Local source path for the current file.
        destination: Local destination path under the moved prefix.
        reason: Human-readable explanation written to audit outputs.
        s3_relative_path: Canonical S3-relative path of the destination.
    """

    source: Path
    destination: Path
    reason: str
    s3_relative_path: str


def load_prefix_moves_from_report(
    report_path: Path,
    *,
    bucket: str,
    root_prefix: str,
) -> list[PrefixMove]:
    """Load applied S3 sorted-prefix moves from a mismatch correction report.

    Args:
        report_path: JSON sorted-media mismatch apply report to read.
        bucket: Expected S3 bucket for sync report URIs.
        root_prefix: Canonical sorted root prefix inside the bucket.

    Returns:
        Deduplicated prefix moves in report order.
    """

    payload = load_json_object(report_path)
    prefix_moves: list[PrefixMove] = []
    seen: set[tuple[str, str]] = set()
    for item in payload.get("syncs", []):
        if not isinstance(item, dict):
            continue
        prefix_move = prefix_move_from_report_sync(
            item,
            bucket=bucket,
            root_prefix=root_prefix,
        )
        if prefix_move is None:
            continue
        key = (prefix_move.source_prefix, prefix_move.destination_prefix)
        if key in seen:
            continue
        seen.add(key)
        prefix_moves.append(prefix_move)
    return prefix_moves


def prefix_move_from_report_sync(
    item: dict[object, object],
    *,
    bucket: str,
    root_prefix: str,
) -> PrefixMove | None:
    """Convert one correction-report sync row into a local prefix move.

    Args:
        item: One `syncs` row from a sorted mismatch correction report.
        bucket: Expected S3 bucket for report URIs.
        root_prefix: Canonical sorted root prefix inside the bucket.

    Returns:
        A `PrefixMove` for completed source-to-destination syncs, or `None` for rows that
        were not synced or do not move a prefix.

    Raises:
        ValueError: If a synced row references a non-S3 URI, a different bucket, or a key
            outside `root_prefix`.
    """

    if item.get("status") != "synced":
        return None
    source_uri = str(item.get("source_uri") or "")
    destination_uri = str(item.get("destination_uri") or "")
    source = s3_uri_to_relative_prefix(
        source_uri,
        bucket=bucket,
        root_prefix=root_prefix,
    )
    destination = s3_uri_to_relative_prefix(
        destination_uri,
        bucket=bucket,
        root_prefix=root_prefix,
    )
    if not source or not destination or source == destination:
        return None
    return PrefixMove(source, destination)


def s3_uri_to_relative_prefix(uri: str, *, bucket: str, root_prefix: str) -> str:
    """Convert a report S3 URI into a path relative to the canonical sorted root.

    Args:
        uri: S3 URI from a correction-report sync row.
        bucket: Expected S3 bucket name.
        root_prefix: Canonical sorted root prefix inside the bucket.

    Returns:
        Prefix relative to `root_prefix`, without leading or trailing slashes.

    Raises:
        ValueError: If `uri` is not an S3 URI, references another bucket, or is outside the
            sorted root prefix.
    """

    try:
        uri_bucket, key = _parse_s3_uri(uri, preserve_trailing_slash=True)
    except ValueError as exc:
        raise ValueError(f"expected s3:// URI in sync report: {uri}") from exc
    if uri_bucket != bucket:
        raise ValueError(f"sync report bucket {uri_bucket!r} does not match {bucket!r}")
    if not key.startswith(root_prefix):
        raise ValueError(f"sync report URI is outside sorted root: {uri}")
    return key[len(root_prefix) :].strip("/")


def list_local_entries(root: Path) -> list[ObjectEntry]:
    """Scan the local sorted tree into relative file entries.

    Args:
        root: Local ``SORTED`` folder to scan.

    Returns:
        One entry for each file that the S3 inventory does not ignore.
    """

    entries: list[ObjectEntry] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if _is_ignored_s3_object_path(relative):
            continue
        entries.append(ObjectEntry(relative))
    return entries


def matching_prefix_move(
    relative_path: str,
    prefix_moves: Sequence[PrefixMove],
) -> PrefixMove | None:
    """Return the deepest matching prefix move for a relative local path.

    Args:
        relative_path: Local file path relative to the sorted root.
        prefix_moves: Candidate prefix moves. The deepest source prefix wins.

    Returns:
        The first source prefix that contains `relative_path`, or `None` when no move applies.
    """

    ordered_moves = sorted(
        prefix_moves,
        key=lambda item: len(PurePosixPath(item.source_prefix).parts),
        reverse=True,
    )
    for prefix_move in ordered_moves:
        source = prefix_move.source_prefix
        if relative_path == source or relative_path.startswith(source + "/"):
            return prefix_move
    return None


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
                local_root / local.relative_path,
                local_root / destination_relative,
                "matched by applied S3 sorted-prefix correction",
                destination_relative,
            )
        )
    return plans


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
                    "action": PLAN_ACTION,
                    "source": str(plan.source),
                    "destination": str(plan.destination),
                    "reason": plan.reason,
                    "s3_relative_path": plan.s3_relative_path,
                }
            )


def action_counts(plans: Sequence[MovePlan]) -> dict[str, int]:
    """Count the planned moves for the reconcile report.

    Args:
        plans: Alignment plans to summarize.

    Returns:
        The move count keyed by the plan action, or an empty mapping for no plans.
    """

    return {PLAN_ACTION: len(plans)} if plans else {}


__all__ = [
    "PLAN_ACTION",
    "MovePlan",
    "ObjectEntry",
    "PrefixMove",
    "action_counts",
    "list_local_entries",
    "load_prefix_moves_from_report",
    "matching_prefix_move",
    "plan_prefix_alignment",
    "prefix_move_from_report_sync",
    "s3_uri_to_relative_prefix",
    "write_plan_csv",
]
