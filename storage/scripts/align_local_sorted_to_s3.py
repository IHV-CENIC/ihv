#!/usr/bin/env python3
"""Move local sorted media files to match the current S3 sorted layout.

The nightly upload job syncs the local IHV-UPLOAD tree to S3. If files that were moved in S3
still exist at their old local paths, the next upload can recreate duplicate S3 objects. Copy
this script and its sibling helper modules to that local machine, change into its
`IHV-UPLOAD/_sorted_data/BLOCKS` folder, and run it there. It plans local filesystem moves
under the current `BLOCKS` folder so local paths match the live S3 keys before the upload runs.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from align_local_sorted_to_s3_inventory import (  # noqa: E402
    DEFAULT_S3_ROOT,
    ObjectEntry,
    PrefixMove,
    list_folder_structure_entries,
    list_local_entries,
    list_s3_entries,
    load_local_entries,
    load_prefix_moves_from_report,
    parse_folder_structure_line,
    parse_s3_uri,
    resolve_blocks_root,
    s3_uri_to_relative_prefix,
    should_ignore,
)
from align_local_sorted_to_s3_planning import (  # noqa: E402
    MovePlan,
    action_counts,
    apply_plans,
    choose_target,
    common_suffix_score,
    matching_prefix_move,
    normalize_path,
    normalize_segment,
    plan_local_alignment,
    plan_prefix_alignment,
    prune_empty_dirs,
    target_path_plan,
    write_plan_csv,
)
from align_local_sorted_to_s3_shell import shell_quote, write_shell_script  # noqa: E402


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-root",
        default=".",
        help=(
            "Local BLOCKS root. Defaults to the current working directory, so the expected "
            "usage is: cd /path/to/IHV-UPLOAD/_sorted_data/BLOCKS && run this script."
        ),
    )
    parser.add_argument(
        "--s3-root",
        default=DEFAULT_S3_ROOT,
        help=f"Canonical S3 sorted BLOCKS root. Default: {DEFAULT_S3_ROOT}",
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
        "--include-hidden",
        action="store_true",
        help="Include .DS_Store, .gitkeep, and AppleDouble sidecar files.",
    )
    parser.add_argument(
        "--plan-csv",
        default="local-sorted-s3-alignment-plan.csv",
        help="Write the move/skip plan to this CSV path.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    local_root = resolve_blocks_root(Path(args.local_root).expanduser())
    if not local_root.is_dir():
        print(f"ERROR: local sorted root not found: {local_root}", file=sys.stderr)
        return 2
    if local_root.name != "BLOCKS":
        print(
            "WARNING: local root is not named BLOCKS. "
            "Pass --local-root explicitly if this is intentional.",
            file=sys.stderr,
        )

    bucket, prefix = parse_s3_uri(args.s3_root)
    local_entries = load_local_entries(
        local_root,
        folder_structure=args.folder_structure,
        include_hidden=args.include_hidden,
    )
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
            include_hidden=args.include_hidden,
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
    print(
        "Summary: "
        + ", ".join(f"{name}={counts[name]}" for name in sorted(counts))
    )
    if not args.execute:
        print("Dry run only. Re-run with --execute to move files.")
        return 0

    apply_plans(
        plans,
        remove_duplicates=args.remove_duplicates,
    )
    if args.prune_empty_dirs:
        prune_empty_dirs(local_root)
    print("OK: local sorted tree alignment complete")
    return 0


__all__ = [
    "DEFAULT_S3_ROOT",
    "MovePlan",
    "ObjectEntry",
    "PrefixMove",
    "action_counts",
    "apply_plans",
    "choose_target",
    "common_suffix_score",
    "list_folder_structure_entries",
    "list_local_entries",
    "list_s3_entries",
    "load_local_entries",
    "load_prefix_moves_from_report",
    "matching_prefix_move",
    "normalize_path",
    "normalize_segment",
    "parse_args",
    "parse_folder_structure_line",
    "parse_s3_uri",
    "plan_local_alignment",
    "plan_prefix_alignment",
    "prune_empty_dirs",
    "resolve_blocks_root",
    "s3_uri_to_relative_prefix",
    "shell_quote",
    "should_ignore",
    "target_path_plan",
    "write_plan_csv",
    "write_shell_script",
]


if __name__ == "__main__":
    raise SystemExit(main())
