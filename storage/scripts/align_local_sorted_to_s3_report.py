"""Load sorted-prefix corrections and write local alignment audit reports."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from common.io.json_helpers import load_json_object
from storage.s3.s3_uri import parse_s3_uri as _parse_s3_uri

from .align_local_sorted_to_s3_contracts import MovePlan as _MovePlan


@dataclass(frozen=True)
class PrefixMove:
    """One source-to-destination sorted prefix correction."""

    source_prefix: str
    destination_prefix: str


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


def write_plan_csv(path: Path, plans: Sequence[_MovePlan]) -> None:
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


def action_counts(plans: Iterable[_MovePlan]) -> dict[str, int]:
    """Count planned actions by action name.

    Args:
        plans: Alignment plans to summarize.

    Returns:
        Counts keyed by each plan's action name in first-seen order.
    """

    counts: dict[str, int] = {}
    for plan in plans:
        counts[plan.action] = counts.get(plan.action, 0) + 1
    return counts


__all__ = [
    "PrefixMove",
    "action_counts",
    "load_prefix_moves_from_report",
    "prefix_move_from_report_sync",
    "s3_uri_to_relative_prefix",
    "write_plan_csv",
]
