"""Load sorted-mismatch report prefix moves for local alignment planning."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


RETIRED_SORTED_PREFIX = "IHV_UPLOAD/_sorted_data"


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

    payload = json.loads(report_path.read_text(encoding="utf-8"))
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
    if _is_retired_sorted_sync(source_uri, destination_uri, bucket=bucket):
        return None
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


def _is_retired_sorted_sync(source_uri: str, destination_uri: str, *, bucket: str) -> bool:
    """Return whether a completed report row is wholly inside the retired sorted tree."""

    retired_uri = f"s3://{bucket}/{RETIRED_SORTED_PREFIX}/"
    return source_uri.startswith(retired_uri) and destination_uri.startswith(retired_uri)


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

    if not uri.startswith("s3://"):
        raise ValueError(f"expected s3:// URI in sync report: {uri}")
    body = uri.removeprefix("s3://")
    uri_bucket, _, key = body.partition("/")
    if uri_bucket != bucket:
        raise ValueError(f"sync report bucket {uri_bucket!r} does not match {bucket!r}")
    if not key.startswith(root_prefix):
        raise ValueError(f"sync report URI is outside sorted root: {uri}")
    return key[len(root_prefix) :].strip("/")


__all__ = [
    "PrefixMove",
    "load_prefix_moves_from_report",
    "prefix_move_from_report_sync",
    "s3_uri_to_relative_prefix",
]
