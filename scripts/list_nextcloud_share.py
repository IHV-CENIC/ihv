#!/usr/bin/env python3
"""List files in a public Nextcloud share (no downloads).

Reads `NEXTCLOUD_SHARE` from the environment (a URL like `https://host/s/<token>`) and
uses WebDAV (`/public.php/webdav`) to list entries.

This is intentionally a *listing-only* tool so you can validate connectivity and
inventory large shares before mirroring to S3.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from scripts.nextcloud_share import (
        NextcloudPublicShareWebDav as NextcloudPublicShareWebDavType,
    )
    from scripts.nextcloud_share import NextcloudShareError as NextcloudShareErrorType

REPO_ROOT = Path(__file__).resolve().parents[1]


def _as_record(entry) -> dict:
    """Convert a WebDAV entry object into the serialized output record shape.

    Args:
        entry: ``WebDavEntry`` instance returned by the share client.

    Returns:
        JSON-serializable metadata for one file entry.
    """

    lm = entry.last_modified
    return {
        "path": entry.path,
        "size": entry.size,
        "etag": entry.etag,
        "last_modified": lm.isoformat() if lm is not None else None,
    }


def _load_nextcloud_share_api() -> tuple[
    type["NextcloudPublicShareWebDavType"],
    type["NextcloudShareErrorType"],
]:
    """Load the Nextcloud WebDAV helper classes for both package and direct-script execution.

    Returns:
        The ``(NextcloudPublicShareWebDav, NextcloudShareError)`` symbols from the helper
        module.
    """

    try:
        module = importlib.import_module("scripts.nextcloud_share")
    except ModuleNotFoundError:
        module = importlib.import_module("nextcloud_share")
    return (
        cast(type["NextcloudPublicShareWebDavType"], module.NextcloudPublicShareWebDav),
        cast(type["NextcloudShareErrorType"], module.NextcloudShareError),
    )


def main() -> int:
    """Parse CLI arguments, list the share contents, and emit the requested format."""

    NextcloudPublicShareWebDav, NextcloudShareError = _load_nextcloud_share_api()

    parser = argparse.ArgumentParser(
        description="List files in a public Nextcloud share (WebDAV) without downloading",
    )
    parser.add_argument(
        "--share-url",
        default=os.environ.get("NEXTCLOUD_SHARE", ""),
        help="Public share URL (defaults to env NEXTCLOUD_SHARE)",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("NEXTCLOUD_SHARE_PASSWORD", ""),
        help="Share password if the link is password-protected (env NEXTCLOUD_SHARE_PASSWORD)",
    )
    parser.add_argument(
        "--remote-dir",
        default="/",
        help="Remote directory within the share to list (default: /)",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        default=True,
        help="Recursively list all files under --remote-dir (default: on)",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_false",
        dest="recursive",
        help="Only list immediate children of --remote-dir",
    )
    parser.add_argument(
        "--format",
        choices=["jsonl", "json", "text"],
        default="jsonl",
        help="Output format (default: jsonl)",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "data" / "nextcloud_share_listing.jsonl"),
        help=(
            "Output path (default: data/nextcloud_share_listing.jsonl). "
            "Use '-' to write to stdout."
        ),
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=0,
        help="If >0, stop after listing this many files (for quick smoke tests)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout seconds per request (default: 30)",
    )

    args = parser.parse_args()
    if not args.share_url.strip():
        print("ERROR: missing NEXTCLOUD_SHARE (or pass --share-url)", file=sys.stderr)
        return 2

    client = NextcloudPublicShareWebDav(
        share_url=args.share_url,
        password=args.password,
        timeout_seconds=args.timeout,
    )

    max_files = args.max_files if args.max_files and args.max_files > 0 else None

    try:
        if args.recursive:
            iterator = client.iter_files(args.remote_dir)
        else:
            iterator = (e for e in client.listdir(args.remote_dir) if not e.is_dir)
    except NextcloudShareError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    out_path = str(args.out)
    out_is_stdout = out_path.strip() == "-"
    if not out_is_stdout:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)

    count = 0
    records: list[dict] = []

    if not out_is_stdout and Path(out_path).exists():
        Path(out_path).unlink()

    out_f = None
    if not out_is_stdout:
        out_f = open(out_path, "a", encoding="utf-8")

    def emit_line(line: str) -> None:
        """Write one formatted output line to stdout or to the open file handle.

        Args:
            line: Serialized line to emit in text or JSONL mode.
        """

        if out_is_stdout:
            print(line)
            return
        assert out_f is not None
        out_f.write(line + "\n")

    try:
        for entry in iterator:
            record = _as_record(entry)
            count += 1

            if args.format == "jsonl":
                emit_line(json.dumps(record, ensure_ascii=False))
            elif args.format == "text":
                size = record.get("size")
                size_str = str(size) if size is not None else "?"
                emit_line(f"{size_str}\t{record['path']}")
            else:
                records.append(record)

            if max_files is not None and count >= max_files:
                break
    except NextcloudShareError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    finally:
        if out_f is not None:
            out_f.close()

    if args.format == "json":
        payload = {
            "share_url": args.share_url,
            "remote_dir": args.remote_dir,
            "file_count": count,
            "files": records,
        }
        if out_is_stdout:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            Path(out_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    if not out_is_stdout:
        print(f"Listed {count} files -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
