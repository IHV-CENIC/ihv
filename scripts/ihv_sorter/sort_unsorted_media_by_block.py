#!/usr/bin/env python3
"""Assign unsorted media to IHV blocks using GPS metadata and KML polygons.

Set semantics:
- I360: each video file is its own set.
- M3M and MINI: each immediate subfolder is a set; each image/video in that set is assigned.
- Other sources: each media-containing folder is treated as a set.

Outputs a report named `SORTED <date>.txt` by default.
"""

from __future__ import annotations

import os
import sys
from typing import Any

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PACKAGE_ROOT = os.path.dirname(_SCRIPT_DIR)
_REPO_ROOT = os.path.dirname(_PACKAGE_ROOT)
for search_path in (_REPO_ROOT, _PACKAGE_ROOT, _SCRIPT_DIR):
    if search_path not in sys.path:
        sys.path.insert(0, search_path)


def _load_sorter_helpers() -> tuple[Any, Any, Any, Any, Any, Any, Any]:
    """Import the split sorter modules used by the CLI entrypoint.

    Delaying these imports keeps the top-level script lightweight when callers only need the
    module metadata or CLI help, while still returning the shared helpers in one stable tuple
    assignment for the entrypoint body below.

    Returns:
        A tuple containing the orchestration, report-writing, output-path, runtime, S3 runtime,
        inventory, and set-reuse helper modules used by :func:`main`.
    """

    from scripts.ihv_sorter import orchestration as imported_orchestration
    from scripts.ihv_sorter import reporting_io as imported_reporting_io
    from scripts.ihv_sorter import reporting_paths as imported_reporting_paths
    from scripts.ihv_sorter import runtime as imported_runtime
    from scripts.ihv_sorter import runtime_s3 as imported_runtime_s3
    from scripts.ihv_sorter import scan_inventory as imported_scan_inventory
    from scripts.ihv_sorter import set_reuse as imported_set_reuse

    return (
        imported_orchestration,
        imported_reporting_io,
        imported_reporting_paths,
        imported_runtime,
        imported_runtime_s3,
        imported_scan_inventory,
        imported_set_reuse,
    )


(
    ORCHESTRATION,
    REPORTING_IO,
    REPORTING_PATHS,
    RUNTIME,
    RUNTIME_S3,
    SCAN_INVENTORY,
    SET_REUSE,
) = _load_sorter_helpers()


def main() -> int:
    """Run one sorter pass from CLI arguments through final report emission.

    Returns:
        Process exit status code suitable for ``SystemExit``.
    """

    args = RUNTIME.parse_args()

    input_context = RUNTIME_S3.resolve_sorter_input_context(
        args.unsorted_root,
        s3_endpoint_url=args.s3_endpoint_url,
    )
    unsorted_root = input_context.unsorted_root
    s3_mode = input_context.s3_mode
    s3ctx = input_context.s3ctx
    temp_dir_ctx = input_context.temp_dir_ctx

    kml_dir = args.kml_dir.resolve()
    RUNTIME.validate_sorter_paths(
        unsorted_root=unsorted_root,
        kml_dir=kml_dir,
        s3_mode=s3_mode,
    )

    output_paths = REPORTING_PATHS.resolve_output_paths(
        args,
        unsorted_root=unsorted_root,
        s3_mode=s3_mode,
    )
    progress = ORCHESTRATION.SorterProgressTracker(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date=args.date,
        source=REPORTING_PATHS.build_source_payload(unsorted_root, s3ctx),
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
    )
    sample_every = max(1, args.sample_density)
    max_points = max(0, args.max_points_per_file)

    try:
        previous_report = SCAN_INVENTORY.load_json_report(output_paths.previous_json_path)

        # Clear and seed the report immediately so progress is visible from the start.
        REPORTING_IO.write_report_header(
            output_paths.report_text_path,
            unsorted_root,
            None,
        )
        progress.write(
            status="running",
            phase="startup",
            message="initializing sorter run",
        )

        block_polygons, block_bounds, block_order = ORCHESTRATION.load_block_context(kml_dir)

        exiftool_runtime = RUNTIME.resolve_exiftool_runtime(
            args.exiftool,
            disable_exiftool=args.no_exiftool,
        )
        exiftool_path = exiftool_runtime.path
        use_exiftool = exiftool_runtime.enabled

        max_sets = args.max_sets
        inventory, media_metadata, tree, changes = ORCHESTRATION.prepare_sorter_inventory(
            unsorted_root,
            previous_report=previous_report,
            s3ctx=s3ctx,
        )

        discovered_sets = ORCHESTRATION.discover_sorter_media_sets(
            unsorted_root,
            max_sets=max_sets,
            source_args=args.source,
            s3ctx=s3ctx,
        )

        progress.total_sets = len(discovered_sets)
        REPORTING_IO.write_report_header(
            output_paths.report_text_path,
            unsorted_root,
            progress.total_sets,
        )

        with output_paths.report_text_path.open("a", encoding="utf-8") as handle:
            handle.write(f"Discovered sets: {len(discovered_sets)}\n\n")
            handle.flush()

        set_reports = ORCHESTRATION.process_discovered_sets(
            discovered_sets,
            unsorted_root=unsorted_root,
            report_text_path=output_paths.report_text_path,
            default_date=args.date,
            max_files_per_set=args.max_files_per_set,
            s3ctx=s3ctx,
            block_polygons=block_polygons,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_path or "exiftool",
            sample_every=sample_every,
            max_points=max_points,
            block_bounds=block_bounds,
            folder_density=args.folder_density,
            force_sidecar_and_metadata=args.force_sidecar_and_metadata,
            inventory=inventory,
            media_metadata=media_metadata,
            block_order=block_order,
            progress=progress,
            previous_report=previous_report,
        )

        ORCHESTRATION.write_final_sorter_outputs(
            output_paths,
            progress=progress,
            previous_report=previous_report,
            changes=changes,
            unsorted_root=unsorted_root,
            run_date=args.date,
            inventory=inventory,
            tree=tree,
            set_reports=set_reports,
            s3ctx=s3ctx,
            media_metadata=media_metadata,
        )

        print(f"WROTE {output_paths.report_text_path}")
        print(f"JSON {output_paths.json_report_path}")
        print(f"SETS {progress.processed_sets}")
        print(f"REUSED {SET_REUSE.count_reused_set_reports(set_reports)}")
        return 0
    except Exception as exc:
        try:
            progress.write(
                status="failed",
                phase="failed",
                message=str(exc),
            )
        except Exception:
            pass
        raise
    finally:
        if temp_dir_ctx is not None:
            temp_dir_ctx.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
