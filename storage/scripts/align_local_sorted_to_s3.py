#!/usr/bin/env python3
"""Move local sorted media files to match the current S3 sorted layout.

The nightly upload job copies the local IHV-UPLOAD tree to S3. If files that were moved in S3
still exist at their old local paths, the next upload can recreate duplicate S3 objects. Copy
this script and its sibling helper modules to that local machine, change into its `IHV/SORTED`
folder, and run it there. It plans local filesystem moves under the canonical `SORTED` folder
so block and non-block paths match the live S3 keys before the upload runs.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence

from .align_local_sorted_to_s3_execution import apply_plans
from .align_local_sorted_to_s3_folder_structure import list_folder_structure_entries
from .align_local_sorted_to_s3_inventory import (
    DEFAULT_S3_ROOT,
    list_s3_entries,
    list_local_entries,
    resolve_sorted_root,
)
from .align_local_sorted_to_s3_planning import (
    plan_local_alignment,
    plan_prefix_alignment,
)
from .align_local_sorted_to_s3_report import (
    action_counts,
    load_prefix_moves_from_report,
    write_plan_csv,
)
from .align_local_sorted_to_s3_shell import write_shell_script
from .local_files import prune_empty_directories
from storage.s3.s3_uri import parse_s3_uri


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse CLI options for local sorted-storage alignment.

    Args:
        argv: Command-line arguments without the executable name.

    Returns:
        Parsed alignment options.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-root",
        default=".",
        help=(
            "Local SORTED root. Defaults to the current working directory, so the expected "
            "usage is: cd /path/to/IHV/SORTED && run this script. A supplied BLOCKS path is "
            "resolved to its SORTED parent."
        ),
    )
    parser.add_argument(
        "--s3-root",
        default=DEFAULT_S3_ROOT,
        help=f"Canonical S3 sorted root. Default: {DEFAULT_S3_ROOT}",
    )
    parser.add_argument("--endpoint-url", default=os.environ.get("S3_ENDPOINT_URL"))
    parser.add_argument("--profile", default=os.environ.get("AWS_PROFILE"))
    parser.add_argument("--aws-bin", default="aws")
    parser.add_argument("--execute", action="store_true", help="Apply moves.")
    parser.add_argument(
        "--folder-structure",
        help=(
            "Read local paths from a macOS-style folder_structure.txt instead of scanning "
            "--local-root. Use this when generating a static move script for another machine."
        ),
    )
    parser.add_argument(
        "--sync-report",
        help=(
            "Dagster sorted-media mismatch apply report JSON. When provided, plan moves from "
            "the report source_uri/destination_uri prefix mappings instead of fuzzy S3 object "
            "matching."
        ),
    )
    parser.add_argument(
        "--emit-shell-script",
        help="Write a standalone bash move script for the planned moves.",
    )
    parser.add_argument(
        "--remove-duplicates",
        action="store_true",
        help="When destination already exists with the same size, delete the old source.",
    )
    parser.add_argument(
        "--prune-empty-dirs",
        action="store_true",
        help="After --execute, remove empty directories left under the local root.",
    )
    parser.add_argument(
        "--plan-csv",
        default="local-sorted-s3-alignment-plan.csv",
        help="Write the move/skip plan to this CSV path.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the local sorted-storage alignment planner and optional executor.

    Args:
        argv: Optional command-line arguments. When omitted, `sys.argv[1:]` is used.

    Returns:
        Process exit code. Returns `0` for a successful plan or execution and `2` when the
        requested local root cannot be found.
    """

    args = parse_args(argv or sys.argv[1:])
    local_root = resolve_sorted_root(Path(args.local_root).expanduser())
    if not local_root.is_dir():
        print(f"ERROR: local sorted root not found: {local_root}", file=sys.stderr)
        return 2
    if local_root.name != "SORTED":
        print(
            "WARNING: local root is not named SORTED. "
            "Pass --local-root explicitly if this is intentional.",
            file=sys.stderr,
        )

    bucket, prefix = parse_s3_uri(args.s3_root)
    if prefix:
        prefix += "/"
    if args.folder_structure:
        local_entries = list_folder_structure_entries(Path(args.folder_structure))
    else:
        local_entries = list_local_entries(local_root)
    if args.sync_report:
        prefix_moves = load_prefix_moves_from_report(
            Path(args.sync_report),
            bucket=bucket,
            root_prefix=prefix,
        )
        plans = plan_prefix_alignment(local_root, local_entries, prefix_moves)
    else:
        s3_entries = list_s3_entries(
            args.aws_bin,
            bucket,
            prefix,
            endpoint_url=args.endpoint_url,
            profile=args.profile,
        )
        plans = plan_local_alignment(local_root, local_entries, s3_entries)
    write_plan_csv(Path(args.plan_csv), plans)
    if args.emit_shell_script:
        write_shell_script(Path(args.emit_shell_script), plans)

    counts = action_counts(plans)
    print(f"Local root: {local_root}")
    print(f"S3 root:    s3://{bucket}/{prefix}")
    print(f"Plan CSV:   {args.plan_csv}")
    if args.emit_shell_script:
        print(f"Shell:      {args.emit_shell_script}")
    print("Summary: " + ", ".join(f"{name}={counts[name]}" for name in sorted(counts)))
    if not args.execute:
        print("Dry run only. Re-run with --execute to move files.")
        return 0

    apply_plans(
        plans,
        remove_duplicates=args.remove_duplicates,
    )
    if args.prune_empty_dirs:
        prune_empty_directories(local_root)
    print("OK: local sorted tree alignment complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
