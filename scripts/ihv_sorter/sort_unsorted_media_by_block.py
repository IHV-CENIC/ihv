#!/usr/bin/env python3
"""Assign unsorted media to IHV blocks using GPS metadata and KML polygons.

Set semantics:
- I360: each video file is its own set.
- M3M: each immediate subfolder is a set; each image/video in that set is assigned.
- MINI: files sharing a DJI timestamp/index filename token form one logical set, so one
  subfolder can contain multiple Mini video sets.
- Other sources: each media-containing folder is treated as a set.

Outputs a report named `SORTED <date>.txt` by default.
"""

from __future__ import annotations

try:
    from scripts.ihv_sorter.direct_script_bootstrap import bootstrap_sorter_paths
except ModuleNotFoundError:
    from direct_script_bootstrap import bootstrap_sorter_paths


bootstrap_sorter_paths()

from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
from scripts.ihv_sorter.orchestration import (
    SorterProgressTracker,
    SorterSetProcessingRequest,
    discover_sorter_media_sets,
    load_block_context,
    prepare_sorter_inventory,
    process_discovered_sets,
    write_final_sorter_outputs,
)
from scripts.ihv_sorter.reporting_io import write_report_header
from scripts.ihv_sorter.reporting_paths import build_source_payload, resolve_output_paths
from scripts.ihv_sorter.runtime import (
    parse_args,
    resolve_exiftool_runtime,
    validate_sorter_paths,
)
from scripts.ihv_sorter.runtime_s3 import resolve_sorter_input_context
from scripts.ihv_sorter.scan_inventory_reports import load_json_report
from scripts.ihv_sorter.set_reuse import count_reused_set_reports


def main() -> int:
    """Run one sorter pass from CLI arguments through final report emission.

    Returns:
        Process exit status code suitable for ``SystemExit``.
    """

    args = parse_args()

    input_context = resolve_sorter_input_context(
        args.unsorted_root,
        s3_endpoint_url=args.s3_endpoint_url,
    )
    unsorted_root = input_context.unsorted_root
    s3_mode = input_context.s3_mode
    s3ctx = input_context.s3ctx
    temp_dir_ctx = input_context.temp_dir_ctx

    kml_dir = args.kml_dir.resolve()
    validate_sorter_paths(
        unsorted_root=unsorted_root,
        kml_dir=kml_dir,
        s3_mode=s3_mode,
    )

    output_paths = resolve_output_paths(
        args,
        unsorted_root=unsorted_root,
        s3_mode=s3_mode,
    )
    progress = SorterProgressTracker(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date=args.date,
        source=build_source_payload(unsorted_root, s3ctx),
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
    )
    sample_every = max(1, args.sample_density)
    max_points = max(0, args.max_points_per_file)

    try:
        previous_report = load_json_report(output_paths.previous_json_path)

        # Clear and seed the report immediately so progress is visible from the start.
        write_report_header(
            output_paths.report_text_path,
            unsorted_root,
            None,
        )
        progress.write(
            status="running",
            phase="startup",
            message="initializing sorter run",
        )

        block_polygons, block_bounds, block_order = load_block_context(kml_dir)

        exiftool_runtime = resolve_exiftool_runtime(
            args.exiftool,
            disable_exiftool=args.no_exiftool,
        )
        exiftool_path = exiftool_runtime.path
        use_exiftool = exiftool_runtime.enabled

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
        write_report_header(
            output_paths.report_text_path,
            unsorted_root,
            progress.total_sets,
        )

        with output_paths.report_text_path.open("a", encoding="utf-8") as handle:
            handle.write(f"Discovered sets: {len(discovered_sets)}\n\n")
            handle.flush()

        set_reports = process_discovered_sets(
            discovered_sets,
            request=SorterSetProcessingRequest(
                unsorted_root=unsorted_root,
                report_text_path=output_paths.report_text_path,
                default_date=args.date,
                max_files_per_set=args.max_files_per_set,
                gps_settings=GpsAssignmentSettings(
                    s3ctx=s3ctx,
                    block_polygons=block_polygons,
                    use_exiftool=use_exiftool,
                    exiftool_cmd=exiftool_path or "exiftool",
                    sample_every=sample_every,
                    max_points=max_points,
                    block_bounds=block_bounds,
                    folder_density=args.folder_density,
                    force_sidecar_and_metadata=args.force_sidecar_and_metadata,
                ),
                inventory=inventory,
                media_metadata=media_metadata,
                block_order=block_order,
                progress=progress,
            ),
            previous_report=previous_report,
        )

        write_final_sorter_outputs(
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
