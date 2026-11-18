#!/usr/bin/env python3
"""Compare complete source inventories before accepting a file migration."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from storage.s3.s3_object_metadata import normalize_s3_etag  # noqa: E402


def _read_inventory(path: Path, prefix: str) -> tuple[dict[str, tuple[int, str]], str]:
    """Read exact identities and hash the same bytes used by the CSV parser."""

    if path.suffix == ".tmp":
        raise ValueError(f"Inventory is not complete: {path}")
    objects: dict[str, tuple[int, str]] = {}
    digest = hashlib.sha256()
    with path.open("rb") as handle:

        def lines() -> Iterator[str]:
            for line in handle:
                digest.update(line)
                yield line.decode("utf-8")

        for row_number, row in enumerate(csv.reader(lines(), strict=True), start=1):
            if len(row) != 3:
                raise ValueError(f"Expected three columns at {path}:{row_number}")
            size_text, raw_etag, key = row
            size = int(size_text)
            etag = normalize_s3_etag(raw_etag)
            if size < 0 or not etag:
                raise ValueError(f"Invalid size or ETag at {path}:{row_number}")
            if not key.startswith(prefix):
                raise ValueError(f"Key is outside prefix {prefix!r} at {path}:{row_number}")
            if key in objects:
                raise ValueError(f"Duplicate key at {path}:{row_number}: {key}")
            objects[key] = size, etag
    return objects, digest.hexdigest()


def compare_inventories(before: Path, after: Path, *, prefix: str) -> dict[str, Any]:
    """Report every source identity change without proving destination content.

    Args:
        before: Complete size/ETag/key CSV from the original source listing.
        after: Complete CSV from a later listing of the same bucket and prefix.
        prefix: Exact nonempty source prefix, including its trailing slash.

    Returns:
        Input hashes, object totals, and all added, removed, and changed keys.
        Matching metadata does not establish destination content or a frozen source.
    """

    if not prefix or not prefix.endswith("/"):
        raise ValueError("Source prefix must be nonempty and end with a slash")
    prior, prior_sha256 = _read_inventory(before, prefix)
    current, current_sha256 = _read_inventory(after, prefix)

    def identity(objects: dict[str, tuple[int, str]], key: str) -> dict[str, Any]:
        size, etag = objects[key]
        return {"size": size, "etag": etag}

    added = [
        {"key": key, **identity(current, key)} for key in sorted(current.keys() - prior.keys())
    ]
    removed = [
        {"key": key, **identity(prior, key)} for key in sorted(prior.keys() - current.keys())
    ]
    changed = [
        {"key": key, "before": identity(prior, key), "after": identity(current, key)}
        for key in sorted(prior.keys() & current.keys())
        if prior[key] != current[key]
    ]
    unchanged = len(prior.keys() & current.keys()) - len(changed)
    return {
        "prefix": prefix,
        "before": {
            "path": str(before),
            "sha256": prior_sha256,
            "objects": len(prior),
            "bytes": sum(size for size, _ in prior.values()),
        },
        "after": {
            "path": str(after),
            "sha256": current_sha256,
            "objects": len(current),
            "bytes": sum(size for size, _ in current.values()),
        },
        "summary": {
            "unchanged": unchanged,
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
        },
        "source_metadata_matches": not (added or removed or changed),
        "destination_content_verified": False,
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def main(argv: list[str] | None = None) -> int:
    """Publish a comparison report and return nonzero for any source drift."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    inputs = {args.before.resolve(), args.after.resolve()}
    if args.output.resolve() in inputs or temporary.resolve() in inputs:
        parser.error("Report paths must not replace an input inventory")
    try:
        report = compare_inventories(args.before, args.after, prefix=args.prefix)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Inventory comparison failed: {exc}", file=sys.stderr)
        return 2
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    temporary.replace(args.output)
    print(json.dumps(report["summary"], sort_keys=True))
    return 0 if report["source_metadata_matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
