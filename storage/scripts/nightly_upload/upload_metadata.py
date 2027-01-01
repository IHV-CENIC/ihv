"""Select nightly uploads by metadata, then let rclone verify the selected transfers.

The cache stores remote modification times. A separate durable baseline records approved
legacy size/time snapshots. Neither baseline nor cache claims content verification. Every
run lists S3 again and checks the object's size, ETag, and server time.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import subprocess
import tempfile
import time
from typing import TYPE_CHECKING, Any


if __package__ or TYPE_CHECKING:
    from storage.scripts.nightly_upload.upload_baseline_paths import (
        baseline_path,
        upload_identity,
    )
else:
    from upload_baseline_paths import baseline_path, upload_identity


def timestamp_ns(value: str) -> int | None:
    """Parse rclone's RFC3339 timestamp without losing fractional seconds."""
    try:
        whole, _, fraction = value.replace("Z", "+00:00").partition(".")
        if fraction:
            digits = fraction[: len(fraction) - 6]
            zone = fraction[-6:]
            return int(datetime.fromisoformat(whole + zone).timestamp()) * 10**9 + int(
                digits.ljust(9, "0")
            )
        return int(datetime.fromisoformat(whole).timestamp()) * 10**9
    except (ValueError, OverflowError):
        return None


def _safe_path(name: str) -> str:
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\n" in name or "\r" in name:
        raise ValueError(f"Unsupported upload path: {name!r}")
    return name


def _progress(stage: str, **values: Any) -> None:
    print(json.dumps({"stage": stage, **values}), flush=True)


def select_uploads(
    source: list[dict[str, Any]],
    client: Any,
    bucket: str,
    prefix: str,
    cache: sqlite3.Connection,
    *,
    workers: int = 32,
    baseline: sqlite3.Connection | None = None,
    establish_baseline: bool = False,
) -> list[dict[str, Any]]:
    """Compare local size/time with fresh S3 identity and cached or parallel HEAD metadata.

    Errors abort selection before transfers. Missing timestamps require an upload unless
    an approved legacy baseline matches both current local time and remote identity.
    Callers that copy media must hold the media-operation lock through selection and copying.
    Baseline-only plans bind snapshots to observed identities and do not mutate media.
    """
    local = {_safe_path(row["Path"]): row for row in source}
    if len(local) != len(source):
        raise ValueError("Duplicate source paths")
    cache.execute(
        "CREATE TABLE IF NOT EXISTS metadata "
        "(path TEXT PRIMARY KEY, identity TEXT, mtime TEXT)"
    )
    cached = {row[0]: row[1:] for row in cache.execute("SELECT * FROM metadata")}
    snapshots: dict[str, tuple[str, str]] = {}
    if baseline is not None:
        baseline.execute(
            "CREATE TABLE IF NOT EXISTS baseline "
            "(path TEXT PRIMARY KEY, identity TEXT NOT NULL, mtime TEXT NOT NULL)"
        )
        snapshots = {
            row[0]: (row[1], row[2]) for row in baseline.execute("SELECT * FROM baseline")
        }
    elif establish_baseline:
        raise ValueError("A durable baseline database is required")
    established = reused = 0

    def matches(name: str, identity: str, stamp: str | None) -> bool:
        nonlocal established, reused
        local_stamp = timestamp_ns(local[name]["ModTime"])
        if local_stamp is None:
            return False
        current = str(local_stamp)
        old_baseline = snapshots.get(name)
        if old_baseline is not None:
            if old_baseline[0] == identity:
                matched = old_baseline[1] == current
                reused += int(matched)
                return matched
            # A replacement with authoritative mtime follows normal size/time comparison.
            # This retires the old snapshot after upload without silently rebaselining it.
            return stamp is not None and current == stamp
        if stamp is not None and current == stamp:
            return True
        if establish_baseline and baseline is not None:
            # Only equal-size objects reach this point. Never replace an existing baseline:
            # a later local edit or remote replacement must remain a selected upload.
            baseline.execute(
                "INSERT INTO baseline VALUES (?, ?, ?)", (name, identity, current)
            )
            snapshots[name] = (identity, current)
            established += 1
            return True
        return False

    selected = set(local)
    pending: list[tuple[str, dict[str, Any], str]] = []
    _progress("remote-list", source_files=len(local))
    last_listing_log = time.monotonic()
    listed = 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        listed += len(page.get("Contents", []))
        if time.monotonic() - last_listing_log >= 30:
            _progress("remote-list", listed=listed)
            last_listing_log = time.monotonic()
        for remote in page.get("Contents", []):
            name = remote["Key"][len(prefix) :]
            row = local.get(name)
            if row is None or row["Size"] != remote["Size"]:
                continue
            identity = json.dumps(
                [remote["Size"], remote["ETag"], remote["LastModified"].isoformat()]
            )
            old = cached.get(name)
            if old and old[0] == identity:
                if matches(name, identity, old[1]):
                    selected.discard(name)
            else:
                pending.append((name, remote, identity))
    _progress("metadata-check", requests=len(pending), workers=workers)

    def head(item: tuple[str, dict[str, Any], str]) -> tuple[str, str, str | None]:
        name, remote, identity = item
        result = client.head_object(Bucket=bucket, Key=remote["Key"], IfMatch=remote["ETag"])
        # HEAD uses HTTP-date second precision; Ceph LIST can include fractions.
        # The IfMatch guard checks content identity; server time guards metadata changes.
        if result["ContentLength"] != remote["Size"] or (
            int(result["LastModified"].timestamp()) != int(remote["LastModified"].timestamp())
        ):
            raise RuntimeError(f"S3 object changed during metadata scan: {name}")
        try:
            stamp = str(int(Decimal(result.get("Metadata", {})["mtime"]) * 10**9))
        except (KeyError, InvalidOperation, ValueError, OverflowError):
            stamp = None
        return name, identity, stamp

    last_log = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        count = 0
        # Bound queued requests so a failed HEAD does not leave a full-tree queue to drain.
        for offset in range(0, len(pending), workers * 4):
            for name, identity, stamp in pool.map(
                head, pending[offset : offset + workers * 4]
            ):
                count += 1
                cache.execute(
                    "INSERT OR REPLACE INTO metadata VALUES (?, ?, ?)", (name, identity, stamp)
                )
                if matches(name, identity, stamp):
                    selected.discard(name)
                if time.monotonic() - last_log >= 30:
                    cache.commit()
                    _progress("metadata-check", checked=count, total=len(pending))
                    last_log = time.monotonic()
    cache.commit()
    if baseline is not None:
        baseline.commit()
    _progress("legacy-baseline", established=established, reused=reused)
    return [row for name, row in local.items() if name in selected]


def main() -> None:
    """Run one additive tree copy with metadata selection and retained transfer checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--establish-legacy-baseline", action="store_true")
    parser.add_argument(
        "--baseline-dir",
        type=Path,
        default=Path.home() / "Library/Application Support/IHV/upload-baselines",
    )
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--transfers", type=int, default=8)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("filters", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.establish_legacy_baseline and not args.plan_only:
        parser.error("Baseline creation requires --plan-only")
    if not 1 <= args.workers <= 128 or not 1 <= args.transfers <= 32:
        parser.error("workers must be 1..128 and transfers must be 1..32")
    if not args.destination.startswith(":s3:"):
        parser.error("destination must use :s3:bucket/prefix")
    bucket, _, prefix = args.destination[4:].partition("/")
    prefix = prefix.rstrip("/") + "/" if prefix else ""
    filters = args.filters[1:] if args.filters[:1] == ["--"] else args.filters
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3",
        endpoint_url=os.environ.get("S3_ENDPOINT_URL"),
        config=Config(
            max_pool_connections=args.workers,
            connect_timeout=10,
            # On January 1 one list page of S3 West timed out three times at 30 s and ended
            # the nightly upload. A longer read and more attempts ride out such a stall.
            read_timeout=60,
            retries={"mode": "adaptive", "total_max_attempts": 8},
            s3={"addressing_style": "path"},
        ),
    )
    # Separate caches for each exact endpoint and destination without exposing credentials.
    identity = upload_identity(os.environ.get("S3_ENDPOINT_URL"), bucket, prefix)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    _progress("local-list", source=args.source)
    source = json.loads(
        subprocess.check_output(
            ["rclone", "lsjson", args.source, "--recursive", "--files-only", "--no-mimetype"]
            + filters
        )
    )
    baseline_file = baseline_path(args.baseline_dir, identity, Path(args.source))
    args.baseline_dir.mkdir(parents=True, exist_ok=True)
    with (
        closing(sqlite3.connect(args.cache_dir / f"{identity}.sqlite")) as cache,
        closing(sqlite3.connect(baseline_file)) as baseline,
    ):
        selected = select_uploads(
            source,
            client,
            bucket,
            prefix,
            cache,
            workers=args.workers,
            baseline=baseline,
            establish_baseline=args.establish_legacy_baseline,
        )
    _progress(
        "upload-plan",
        source_files=len(source),
        selected_files=len(selected),
        selected_bytes=sum(row["Size"] for row in selected),
    )
    if not selected or args.plan_only:
        return
    with tempfile.TemporaryDirectory(prefix="ihv-upload-") as temporary:
        paths = Path(temporary) / "files.txt"
        paths.write_text("".join(row["Path"] + "\n" for row in selected), encoding="utf-8")
        subprocess.run(
            [
                "rclone",
                "copy",
                args.source,
                args.destination,
                "--files-from-raw",
                str(paths),
                "--no-check-dest",
                "--retries",
                "1",
                "--transfers",
                str(args.transfers),
                "--checkers",
                str(args.workers),
                "--s3-upload-concurrency",
                "8",
                "--stats",
                "1m",
                "--stats-log-level",
                "NOTICE",
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
