#!/usr/bin/env python3
"""Generate the preferred ``BLOCKS/{block_id}/{yyyy-mm-dd}/images/`` hierarchy.

The repo stores one KML file per block. This helper lists block IDs and prints the matching
image-prefix layout, and it can optionally create the corresponding local directory tree.

Examples:
    python3 storage/scripts/blocks_prefixes.py --date 2026-01-08
    python3 storage/scripts/blocks_prefixes.py --kml-dir studio/BLOCKS --date 2026-01-08
    python3 storage/scripts/blocks_prefixes.py --date 2026-01-08 --mkdir \
        --root splat/data
    python3 storage/scripts/blocks_prefixes.py --mkdir-blocks --root splat/data
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path
from runpy import run_path

_cli_bootstrap = run_path(
    str(Path(__file__).resolve().parents[2] / "splat" / "scripts" / "cli_bootstrap.py")
)
run_cli = _cli_bootstrap["load_cli_utils"](__file__)["run_cli"]


def _default_kml_dir(repo_root: Path) -> Path:
    """Pick the default directory containing per-block KML files.

    Args:
        repo_root: Repository root directory.

    Returns:
        The first existing directory containing per-block KML files.
    """
    candidate_a = repo_root / "ihv" / "blocks"
    candidate_b = repo_root / "studio" / "BLOCKS"
    if candidate_a.is_dir():
        return candidate_a
    return candidate_b


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for block-prefix generation.

    Returns:
        Configured argument parser for the block-prefix CLI.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--kml-dir",
        type=Path,
        default=None,
        help=(
            "Directory containing per-block .kml files (default: first existing local KML dir)"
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

    return parser


def run_with_args(args: argparse.Namespace) -> int:
    """Print or create the preferred block-prefix layout.

    Args:
        args: Parsed CLI arguments controlling KML discovery and optional directory creation.

    Returns:
        Zero on success.

    Raises:
        SystemExit: Raised when the KML directory is missing, contains no KML files, or when
            ``--date`` is omitted for prefix-printing workflows.
    """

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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI entrypoint for block-prefix generation.

    Args:
        argv: Optional argument vector used instead of ``sys.argv``.

    Returns:
        Exit status from ``run_cli``.
    """
    return run_cli(build_parser, run_with_args, argv)


if __name__ == "__main__":
    raise SystemExit(main())
