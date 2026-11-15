"""Export bounded build receipts before an isolated build container exits."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path


def export_receipts(root: Path) -> None:
    """Write complete compressed receipts or an explicit size rejection."""
    for name in ("tests.jsonl", "race.log", "binary-build-info.txt", "help.txt"):
        path = root / name
        if not path.exists():
            continue
        size = path.stat().st_size
        if size > 16 * 1024 * 1024:
            print(json.dumps({"artifact": name, "complete": False, "reason": "raw_limit"}))
            continue
        raw = path.read_bytes()
        packed = gzip.compress(raw, mtime=0)
        if len(packed) > 512 * 1024:
            print(json.dumps({"artifact": name, "complete": False, "reason": "gzip_limit"}))
            continue
        print(
            "IHV_BUILD_ARTIFACT "
            + json.dumps(
                {
                    "artifact": name,
                    "complete": True,
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "gzip_b64": base64.b64encode(packed).decode("ascii"),
                },
                separators=(",", ":"),
            ),
            flush=True,
        )


def main() -> None:
    """Export the fixed receipt set from an explicit build-output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args()
    export_receipts(args.root)


if __name__ == "__main__":
    main()
