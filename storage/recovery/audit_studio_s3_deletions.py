#!/usr/bin/env python3
"""Audit versioned S3 deletions made after the Mac Studio sync cutover.

The scan is read-only. It walks complete object-version histories for the configured prefixes,
matches deleted versions against the current live inventory by exact size and ETag, and emits a
recovery manifest. A deleted key is a recovery candidate only when the key is still absent and
its prior content is not live at another audited key.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
import json
import os
import re
import sys
from collections import Counter, defaultdict
from itertools import islice
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from storage.recovery.aws_cli_json import run_aws_json  # noqa: E402

from common.s3.object_metadata import normalize_s3_etag  # noqa: E402

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


def parse_args() -> argparse.Namespace:
    """Parse the audit CLI arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--endpoint-url", required=True)
    parser.add_argument("--cutoff", required=True, help="Inclusive ISO-8601 UTC timestamp")
    parser.add_argument("--before", help="Optional exclusive ISO-8601 UTC upper bound")
    parser.add_argument("--prefix", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--aws", default=os.environ.get("AWS_CLI", "aws"))
    parser.add_argument("--progress-pages", type=int, default=50)
    parser.add_argument("--transport", choices=("awscli", "sdk"), default="awscli")
    return parser.parse_args()


def parse_timestamp(value: str) -> datetime:
    """Return an aware UTC datetime for an AWS timestamp."""

    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def fingerprint(event: dict[str, Any] | None) -> tuple[int, str] | None:
    """Return the exact size/ETag fingerprint for a version event."""

    if not event:
        return None
    etag = normalize_s3_etag(event.get("etag"))
    size = event.get("size")
    if not etag or not isinstance(size, int):
        return None
    return size, etag


def metadata_class(key: str) -> str | None:
    """Classify Finder and FUSE metadata that should never be restored."""

    name = PurePosixPath(key).name
    if key.startswith(
        (
            "IHV_UPLOAD/_coordination/",
            "IHV_UPLOAD/_dagster_artifacts/",
            "IHV_UPLOAD/_watch/",
        )
    ):
        return "s3_owned_runtime"
    if name.startswith("._"):
        return "appledouble"
    if name == ".DS_Store":
        return "finder_metadata"
    if name.startswith(".fuse_hidden"):
        return "fuse_hidden"
    if re.search(r"-chunking-[^-]+-\d+-\d+$", name):
        return "nextcloud_transfer_part"
    return None


def page_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize version and delete-marker arrays into one ordered event stream."""

    events: list[dict[str, Any]] = []
    for field, kind in (("Versions", "version"), ("DeleteMarkers", "delete_marker")):
        for item in payload.get(field) or []:
            if not isinstance(item, dict):
                continue
            event: dict[str, Any] = {
                "kind": kind,
                "key": str(item.get("Key") or ""),
                "version_id": str(item.get("VersionId") or ""),
                "last_modified": str(item.get("LastModified") or ""),
                "is_latest": bool(item.get("IsLatest")),
            }
            if kind == "version":
                event.update(
                    etag=normalize_s3_etag(item.get("ETag")), size=int(item.get("Size") or 0)
                )
            events.append(event)
    return sorted(events, key=lambda item: (item["key"], item["last_modified"]), reverse=False)


def scan_prefix(
    *,
    aws: str,
    bucket: str,
    endpoint_url: str,
    prefix: str,
    cutoff: datetime,
    before: datetime | None,
    progress_pages: int,
    current_by_fingerprint: dict[tuple[int, str], list[dict[str, Any]]],
    deletion_records: list[dict[str, Any]],
    client: S3Client | None = None,
) -> dict[str, int]:
    """Scan one complete prefix history and append normalized audit records."""

    key_marker = ""
    version_marker = ""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    pages = 0
    event_count = 0
    key_count = 0

    def process_key(events: list[dict[str, Any]]) -> None:
        """Record the live version and qualifying deletions of one complete key."""
        nonlocal key_count
        key_count += 1
        key = events[0]["key"]
        versions = [item for item in events if item["kind"] == "version"]
        current = next((item for item in versions if item["is_latest"]), None)
        current_fingerprint = fingerprint(current)
        if current and current_fingerprint:
            current_by_fingerprint[current_fingerprint].append(current)

        times: list[datetime] = []
        latest: list[dict[str, Any]] = []
        for marker in (item for item in events if item["kind"] == "delete_marker"):
            deleted_at = parse_timestamp(marker["last_modified"])
            if deleted_at < cutoff:
                continue
            if before is not None and deleted_at >= before:
                continue
            if not times and versions:
                # Eligibility uses UTC. The report ranks eligible timestamps by their
                # original text and keeps the first version on a tie, even across pages.
                dated = [(parse_timestamp(v["last_modified"]), v) for v in versions]
                for stamp, version in sorted(dated, key=lambda pair: pair[0]):
                    times.append(stamp)
                    if latest and version["last_modified"] <= latest[-1]["last_modified"]:
                        version = latest[-1]
                    latest.append(version)
            stop = bisect_left(times, deleted_at)
            prior = latest[stop - 1] if stop else None
            deletion_records.append(
                {
                    "prefix": prefix,
                    "key": key,
                    "delete_marker_version_id": marker["version_id"],
                    "deleted_at": marker["last_modified"],
                    "delete_marker_is_latest": marker["is_latest"],
                    "prior_version": prior,
                }
            )

    while True:
        command = [
            aws,
            "--endpoint-url",
            endpoint_url,
            "s3api",
            "list-object-versions",
            "--bucket",
            bucket,
            "--prefix",
            prefix,
            "--max-keys",
            "1000",
            "--output",
            "json",
        ]
        if key_marker:
            command.append(f"--key-marker={key_marker}")
        if version_marker:
            command.append(f"--version-id-marker={version_marker}")
        if client is None:
            payload = run_aws_json(command)
        else:
            request: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix, "MaxKeys": 1000}
            if key_marker:
                request["KeyMarker"] = key_marker
            if version_marker:
                request["VersionIdMarker"] = version_marker
            payload = dict(client.list_object_versions(**request))
        pages += 1
        events = page_events(payload)
        event_count += len(events)
        for event in events:
            grouped[event["key"]].append(event)
        # Only the last key on a truncated page can continue on the next page.
        truncated = bool(payload.get("IsTruncated"))
        ordered_keys = sorted(grouped)
        if truncated and ordered_keys:
            ordered_keys.pop()
        for key in ordered_keys:
            process_key(grouped.pop(key))

        if progress_pages > 0 and pages % progress_pages == 0:
            print(
                f"prefix={prefix} pages={pages} keys={key_count} events={event_count} "
                f"candidate_markers={len(deletion_records)}",
                file=sys.stderr,
                flush=True,
            )
        if not truncated:
            break
        key_marker = str(payload.get("NextKeyMarker") or "")
        version_marker = str(payload.get("NextVersionIdMarker") or "")
        if not key_marker:
            raise RuntimeError(f"Truncated version listing for {prefix} lacked NextKeyMarker")

    return {"pages": pages, "keys": key_count, "events": event_count}


def classify_deletions(
    deletion_records: list[dict[str, Any]],
    current_by_fingerprint: dict[tuple[int, str], list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify every marker and select one current recovery candidate per absent key."""

    current_keys = {
        current["key"] for matches in current_by_fingerprint.values() for current in matches
    }
    counts: dict[tuple[int, str], Counter[str]] = {}
    latest_by_key: dict[str, dict[str, Any]] = {}
    for record in deletion_records:
        key = record["key"]
        prior = record.get("prior_version")
        ignored_class = metadata_class(key)
        prior_fingerprint = fingerprint(prior)
        matches = (
            current_by_fingerprint.get(prior_fingerprint, []) if prior_fingerprint else []
        )
        # Overlapping audited prefixes can list a live key more than once.
        if key in current_keys and matches and prior_fingerprint:
            if prior_fingerprint not in counts:
                counts[prior_fingerprint] = Counter(item["key"] for item in matches)
            count = len(matches) - counts[prior_fingerprint][key]
            sample = list(islice((item for item in matches if item["key"] != key), 3))
        else:
            count, sample = len(matches), matches[:3]
        record["current_match_count"] = count
        record["current_matches"] = sample
        if ignored_class:
            record["classification"] = ignored_class
        elif key in current_keys:
            record["classification"] = "already_live"
        elif prior is None:
            record["classification"] = "missing_prior_version"
        elif count:
            record["classification"] = "moved_or_duplicate"
        else:
            record["classification"] = "true_deletion"
            previous = latest_by_key.get(key)
            if previous is None or record["deleted_at"] > previous["deleted_at"]:
                latest_by_key[key] = record
    candidates = sorted(latest_by_key.values(), key=lambda item: item["key"])
    return deletion_records, candidates


def main() -> int:
    """Run the read-only version audit and write the manifest."""

    args = parse_args()
    cutoff = parse_timestamp(args.cutoff)
    before = parse_timestamp(args.before) if args.before else None
    client: S3Client | None = None
    if args.transport == "sdk":
        from boto3.session import Session
        from botocore.config import Config

        client = Session().client(
            "s3",
            endpoint_url=args.endpoint_url,
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
            config=Config(retries={"max_attempts": 5, "mode": "standard"}),
        )
    current_by_fingerprint: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    deletion_records: list[dict[str, Any]] = []
    scans: dict[str, dict[str, int]] = {}
    for prefix in args.prefix:
        scans[prefix] = scan_prefix(
            aws=args.aws,
            bucket=args.bucket,
            endpoint_url=args.endpoint_url,
            prefix=prefix,
            cutoff=cutoff,
            before=before,
            progress_pages=args.progress_pages,
            current_by_fingerprint=current_by_fingerprint,
            deletion_records=deletion_records,
            client=client,
        )

    records, candidates = classify_deletions(deletion_records, current_by_fingerprint)
    classification_counts: dict[str, int] = defaultdict(int)
    for record in records:
        classification_counts[record["classification"]] += 1
    recovery_bytes = sum(
        int(record.get("prior_version", {}).get("size") or 0) for record in candidates
    )
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "bucket": args.bucket,
        "endpoint_url": args.endpoint_url,
        "cutoff": cutoff.isoformat(),
        "before": before.isoformat() if before else None,
        "prefixes": args.prefix,
        "scans": scans,
        "summary": {
            "delete_markers": len(records),
            "classification_counts": dict(sorted(classification_counts.items())),
            "recovery_candidates": len(candidates),
            "recovery_bytes": recovery_bytes,
        },
        "recovery_candidates": candidates,
        "deletions": sorted(records, key=lambda item: (item["deleted_at"], item["key"])),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload["summary"], indent=2, sort_keys=True))
    print(f"audit_manifest={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
