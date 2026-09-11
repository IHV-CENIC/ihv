#!/usr/bin/env python3
"""Audit versioned S3 deletions made after the Mac Studio sync cutover.

The scan is read-only. It walks complete object-version histories for the configured prefixes,
matches deleted versions against the current live inventory by exact size and ETag, and emits a
recovery manifest. A deleted key is a recovery candidate only when the key is still absent and
its prior content is not live at another audited key.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, TYPE_CHECKING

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

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def run_aws_json(command: list[str]) -> dict[str, Any]:
    """Run an AWS CLI JSON request with bounded retries."""

    for attempt in range(1, 6):
        result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout or "{}")
            if not isinstance(payload, dict):
                raise RuntimeError("AWS CLI response was not an object")
            return payload
        if attempt == 5:
            message = (
                result.stderr.strip() or result.stdout.strip() or "unknown AWS CLI failure"
            )
            raise RuntimeError(message)
        time.sleep(min(2**attempt, 30))
    raise AssertionError("unreachable")


def normalized_etag(value: object) -> str:
    """Normalize an S3 ETag for exact comparisons."""

    return str(value or "").strip().strip('"')


def fingerprint(event: dict[str, Any] | None) -> tuple[int, str] | None:
    """Return the exact size/ETag fingerprint for a version event."""

    if not event:
        return None
    etag = normalized_etag(event.get("etag"))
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
    for item in payload.get("Versions") or []:
        if not isinstance(item, dict):
            continue
        events.append(
            {
                "kind": "version",
                "key": str(item.get("Key") or ""),
                "version_id": str(item.get("VersionId") or ""),
                "last_modified": str(item.get("LastModified") or ""),
                "is_latest": bool(item.get("IsLatest")),
                "etag": normalized_etag(item.get("ETag")),
                "size": int(item.get("Size") or 0),
            }
        )
    for item in payload.get("DeleteMarkers") or []:
        if not isinstance(item, dict):
            continue
        events.append(
            {
                "kind": "delete_marker",
                "key": str(item.get("Key") or ""),
                "version_id": str(item.get("VersionId") or ""),
                "last_modified": str(item.get("LastModified") or ""),
                "is_latest": bool(item.get("IsLatest")),
            }
        )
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
    pending_events: list[dict[str, Any]] = []
    pages = 0
    event_count = 0
    key_count = 0

    def process_key(events: list[dict[str, Any]]) -> None:
        nonlocal key_count
        if not events:
            return
        key_count += 1
        key = events[0]["key"]
        versions = [item for item in events if item["kind"] == "version"]
        current = next((item for item in versions if item["is_latest"]), None)
        current_fingerprint = fingerprint(current)
        if current and current_fingerprint:
            current_by_fingerprint[current_fingerprint].append(current)

        for marker in (item for item in events if item["kind"] == "delete_marker"):
            deleted_at = parse_timestamp(marker["last_modified"])
            if deleted_at < cutoff:
                continue
            if before is not None and deleted_at >= before:
                continue
            prior = max(
                (
                    item
                    for item in versions
                    if parse_timestamp(item["last_modified"]) < deleted_at
                ),
                key=lambda item: item["last_modified"],
                default=None,
            )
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
        events = pending_events + page_events(payload)
        event_count += len(events) - len(pending_events)

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for event in events:
            grouped[event["key"]].append(event)
        ordered_keys = sorted(grouped)
        truncated = bool(payload.get("IsTruncated"))
        held_key = ordered_keys[-1] if truncated and ordered_keys else None
        for key in ordered_keys:
            if key == held_key:
                continue
            process_key(grouped[key])
        pending_events = grouped.get(held_key, []) if held_key else []

        if progress_pages > 0 and pages % progress_pages == 0:
            print(
                f"prefix={prefix} pages={pages} keys={key_count} events={event_count} "
                f"candidate_markers={len(deletion_records)}",
                file=sys.stderr,
                flush=True,
            )
        if not truncated:
            process_key(pending_events)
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
    for record in deletion_records:
        key = record["key"]
        prior = record.get("prior_version")
        ignored_class = metadata_class(key)
        prior_fingerprint = fingerprint(prior)
        matches = (
            current_by_fingerprint.get(prior_fingerprint, []) if prior_fingerprint else []
        )
        other_matches = [item for item in matches if item["key"] != key]
        # Retain enough evidence to identify a move without expanding repeated-content matches
        # into multi-gigabyte reports for metadata/runtime objects with identical fingerprints.
        record["current_match_count"] = len(other_matches)
        record["current_matches"] = other_matches[:3]
        if ignored_class:
            record["classification"] = ignored_class
        elif key in current_keys:
            record["classification"] = "already_live"
        elif prior is None:
            record["classification"] = "missing_prior_version"
        elif other_matches:
            record["classification"] = "moved_or_duplicate"
        else:
            record["classification"] = "true_deletion"

    latest_by_key: dict[str, dict[str, Any]] = {}
    for record in deletion_records:
        if record["classification"] != "true_deletion":
            continue
        previous = latest_by_key.get(record["key"])
        if previous is None or record["deleted_at"] > previous["deleted_at"]:
            latest_by_key[record["key"]] = record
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
