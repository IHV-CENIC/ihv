#!/usr/bin/env python3
"""Generate the preferred BLOCKS/{block_id}/{yyyy-mm-dd}/images/ hierarchy.

This repo stores KML per block (e.g. studio/BLOCKS/*.kml). This script lists
block IDs and prints the corresponding image-prefix layout.

Examples:
  python3 splat/scripts/storage/blocks_prefixes.py --date 2026-01-08
  python3 splat/scripts/storage/blocks_prefixes.py --kml-dir studio/BLOCKS --date 2026-01-08
  python3 splat/scripts/storage/blocks_prefixes.py --date 2026-01-08 --mkdir --root splat/data
    python3 splat/scripts/storage/blocks_prefixes.py --mkdir-blocks --root splat/data
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def _default_kml_dir(repo_root: Path) -> Path:
    """Pick the default directory containing per-block KML files."""
    # Prefer `ihv/blocks/` per TODO, but fall back to `studio/BLOCKS/` (current repo).
    candidate_a = repo_root / "ihv" / "blocks"
    candidate_b = repo_root / "studio" / "BLOCKS"
    if candidate_a.is_dir():
        return candidate_a
    return candidate_b


def main() -> int:
    """Print/create the preferred BLOCKS/{block_id}/{date}/images/ prefix layout."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--kml-dir",
        type=Path,
        default=None,
        help=(
            "Directory containing per-block .kml files (default: ihv/blocks or studio/BLOCKS)"
        ),
    )
    parser.add_argument(
        "--date",
        default=None,
        help=(
            "Capture date in YYYY-MM-DD (used in the hierarchy). Required unless only using"
            " --mkdir-blocks."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("splat/data"),
        help="Local root folder used only with --mkdir (default: splat/data)",
    )
    parser.add_argument(
        "--mkdir",
        action="store_true",
        help="Create local directories under --root matching the hierarchy",
    )
    parser.add_argument(
        "--mkdir-blocks",
        action="store_true",
        help=(
            "Create local block folders under --root/BLOCKS/<block_id>/ "
            "(and write .gitkeep files)"
        ),
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    kml_dir = args.kml_dir or _default_kml_dir(repo_root)

    if not kml_dir.is_dir():
        raise SystemExit(f"KML dir not found: {kml_dir}")

    block_files = sorted(kml_dir.glob("*.kml"))
    if not block_files:
        raise SystemExit(f"No .kml files found under: {kml_dir}")

    if args.mkdir_blocks:
        blocks_root = args.root / "BLOCKS"
        os.makedirs(blocks_root, exist_ok=True)
        (blocks_root / ".gitkeep").touch(exist_ok=True)

        for kml in block_files:
            block_id = kml.stem
            block_dir = blocks_root / block_id
            os.makedirs(block_dir, exist_ok=True)
            (block_dir / ".gitkeep").touch(exist_ok=True)

    if args.mkdir or args.date is not None:
        if args.date is None:
            raise SystemExit("--date is required when printing prefixes or using --mkdir")
        date_str = args.date

        for kml in block_files:
            block_id = kml.stem
            # Match the requested storage layout.
            prefix = f"BLOCKS/{block_id}/{date_str}/images/"
            print(prefix)

            if args.mkdir:
                local_dir = args.root / "BLOCKS" / block_id / date_str / "images"
                os.makedirs(local_dir, exist_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
