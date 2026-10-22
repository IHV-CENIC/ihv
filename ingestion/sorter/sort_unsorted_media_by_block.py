#!/usr/bin/env python3
"""Assign unsorted media to IHV blocks using GPS metadata and live PostGIS polygons.

Set semantics:
- I360: each video file is its own set.
- M3M: each immediate subfolder is a set; each image/video in that set is assigned.
- MINI: files sharing a DJI timestamp/index filename token form one logical set, so one
  subfolder can contain multiple Mini video sets.
- Other sources: each media-containing folder is treated as a set.

Outputs a report named `SORTED <date>.txt` by default.
"""

from __future__ import annotations

from ingestion.sorter.orchestration_discovery import discover_sorter_media_sets
from ingestion.sorter.orchestration_final_outputs import (
    FinalSorterOutputRequest,
    write_final_sorter_outputs,
)
from ingestion.sorter.orchestration_inventory import prepare_sorter_inventory
from ingestion.sorter.orchestration_initial_outputs import (
    initialize_sorter_outputs,
    write_discovered_sets_output,
)
from ingestion.sorter.orchestration_support import load_block_context
from ingestion.sorter.orchestration_gps_settings import build_gps_assignment_settings
from ingestion.sorter.orchestration_run_setup import resolve_sorter_run_setup
from ingestion.sorter.orchestration_set_processing import (
    SorterSetProcessingRequest,
    process_discovered_sets,
)
from ingestion.sorter.sorter_cli import parse_args
from ingestion.sorter.set_reuse import count_reused_set_reports


def main() -> int:
    """Run one sorter pass from CLI arguments through final report emission.

    Returns:
        Process exit status code suitable for ``SystemExit``.
    """

    args = parse_args()
    run_setup = resolve_sorter_run_setup(args)
    input_context = run_setup.input_context
    unsorted_root = input_context.unsorted_root
    s3ctx = input_context.s3ctx
    temp_dir_ctx = input_context.temp_dir_ctx
    output_paths = run_setup.output_paths
    progress = run_setup.progress

    try:
        previous_report = initialize_sorter_outputs(
            output_paths,
            progress=progress,
            unsorted_root=unsorted_root,
        )

        block_polygons, block_bounds, block_order = load_block_context()

        max_sets = args.max_sets
        inventory, media_metadata, tree, changes = prepare_sorter_inventory(
            unsorted_root,
            previous_report=previous_report,
            s3ctx=s3ctx,
        )

        discovered_sets = discover_sorter_media_sets(
            unsorted_root,
            max_sets=max_sets,
            source_args=args.source,
            s3ctx=s3ctx,
        )

        progress.total_sets = len(discovered_sets)
        write_discovered_sets_output(
            output_paths.report_text_path,
            unsorted_root=unsorted_root,
            discovered_count=progress.total_sets,
        )

        gps_settings = build_gps_assignment_settings(
            args,
            s3ctx=s3ctx,
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )

        set_reports = process_discovered_sets(
            discovered_sets,
            request=SorterSetProcessingRequest(
                unsorted_root=unsorted_root,
                report_text_path=output_paths.report_text_path,
                default_date=args.date,
                max_files_per_set=args.max_files_per_set,
                gps_settings=gps_settings,
                inventory=inventory,
                media_metadata=media_metadata,
                block_order=block_order,
                progress=progress,
            ),
            previous_report=previous_report,
        )

        write_final_sorter_outputs(
            FinalSorterOutputRequest(
                output_paths=output_paths,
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
        )

        print(f"WROTE {output_paths.report_text_path}")
        print(f"JSON {output_paths.json_report_path}")
        print(f"SETS {progress.processed_sets}")
        print(f"REUSED {count_reused_set_reports(set_reports)}")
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
