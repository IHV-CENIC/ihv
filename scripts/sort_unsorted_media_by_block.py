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
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ihv_sorter.models import MediaSet, S3Context, SorterOutputPaths

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))


def _load_sorter_helpers() -> tuple[Any, Any, Any, Any, Any, Any, Any, Any, Any, Any, Any]:
    from ihv_sorter import models as imported_models
    from ihv_sorter import gps_assignment as imported_gps_assignment
    from ihv_sorter import gps_localization as imported_gps_localization
    from ihv_sorter import gps_parsing as imported_gps_parsing
    from ihv_sorter import reporting as imported_reporting
    from ihv_sorter import runtime as imported_runtime
    from ihv_sorter import scan_discovery as imported_scan_discovery
    from ihv_sorter import scan_inventory as imported_scan_inventory
    from ihv_sorter import set_reports as imported_set_reports
    from ihv_sorter.set_dates import (
        build_set_date_info as imported_build_set_date_info,
        load_media_metadata_cache as imported_load_media_metadata_cache,
    )

    return (
        imported_models,
        imported_gps_assignment,
        imported_gps_localization,
        imported_gps_parsing,
        imported_reporting,
        imported_runtime,
        imported_scan_discovery,
        imported_scan_inventory,
        imported_set_reports,
        imported_build_set_date_info,
        imported_load_media_metadata_cache,
    )


(
    MODELS,
    GPS_ASSIGNMENT,
    GPS_LOCALIZATION,
    GPS_PARSING,
    REPORTING,
    RUNTIME,
    SCAN_DISCOVERY,
    SCAN_INVENTORY,
    SET_REPORTS,
    build_set_date_info,
    load_media_metadata_cache,
) = _load_sorter_helpers()


@dataclass
class SorterProgressTracker:
    progress_path: Path
    unsorted_root: Path
    run_date: str
    source: dict[str, Any]
    report_text_path: Path
    json_report_path: Path
    processed_sets: int = 0
    total_sets: int | None = None
    current_set: str | None = None
    current_file: str | None = None

    def write(self, *, status: str, phase: str, message: str | None = None) -> None:
        RUNTIME.write_progress_update(
            self.progress_path,
            status=status,
            phase=phase,
            unsorted_root=self.unsorted_root,
            run_date=self.run_date,
            processed_sets=self.processed_sets,
            total_sets=self.total_sets,
            source=self.source,
            report_text_path=self.report_text_path,
            json_report_path=self.json_report_path,
            current_set=self.current_set,
            current_file=self.current_file,
            message=message,
        )


DJI_DIR_RE = re.compile(r"^DJI_(\d{8})\d{4}_\d+$", re.IGNORECASE)
S3_DOWNLOAD_ATTEMPTS = 3
S3_DOWNLOAD_RETRY_DELAYS_SECONDS = (1.0, 2.0)


def write_final_sorter_outputs(
    output_paths: SorterOutputPaths,
    *,
    progress: SorterProgressTracker,
    previous_report: dict[str, Any] | None,
    changes: dict[str, list[dict[str, Any]]],
    unsorted_root: Path,
    run_date: str,
    inventory: dict[str, dict[str, Any]],
    tree: dict[str, Any],
    set_reports: list[dict[str, Any]],
    s3ctx: S3Context | None,
    media_metadata: dict[str, dict[str, Any]],
) -> None:
    progress.write(
        status="running",
        phase="writing_summary",
        message="writing final report outputs",
    )
    REPORTING.append_change_summary(
        output_paths.report_text_path,
        changes,
        REPORTING.previous_generated_at_from_report(previous_report),
        REPORTING.collect_discrepancy_notes(set_reports),
    )
    REPORTING.write_json_report(
        output_paths.json_report_path,
        REPORTING.build_json_report_payload(
            unsorted_root,
            run_date=run_date,
            report_text_path=output_paths.report_text_path,
            inventory_summary=SCAN_INVENTORY.inventory_counts(inventory),
            inventory=inventory,
            tree=tree,
            changes=changes,
            set_reports=set_reports,
            processed_sets=progress.processed_sets,
            source=RUNTIME.build_source_payload(unsorted_root, s3ctx),
            media_metadata=media_metadata,
        ),
    )
    progress.write(
        status="completed",
        phase="completed",
        message="final report written",
    )


def discover_media_sets_for_source(
    unsorted_root: Path,
    *,
    s3ctx: S3Context | None,
    max_sets: int,
    include_sources: set[str],
) -> list[MediaSet]:
    if s3ctx is not None:
        return SCAN_DISCOVERY.discover_sets_from_s3(
            s3ctx,
            max_sets=max(0, max_sets),
            include_sources=include_sources,
        )
    return SCAN_DISCOVERY.discover_sets(
        unsorted_root,
        max_sets=max(0, max_sets),
        include_sources=include_sources,
    )


def media_files_for_analysis(
    media_set: MediaSet,
    *,
    max_files_per_set: int,
) -> list[Path]:
    if max_files_per_set <= 0:
        return media_set.media_files
    return media_set.media_files[:max_files_per_set]


def process_media_set_for_report(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    report_text_path: Path,
    fallback_date: str,
    max_files_per_set: int,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    block_order: dict[str, int] | None,
    progress: SorterProgressTracker,
) -> dict[str, Any]:
    progress.current_set = media_set.set_path.relative_to(unsorted_root).as_posix()
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_set",
        message=f"starting set {progress.processed_sets + 1} of {progress.total_sets}",
    )

    assignments = GPS_ASSIGNMENT.assign_media_set(
        media_set,
        media_files=media_files_for_analysis(
            media_set,
            max_files_per_set=max_files_per_set,
        ),
        s3ctx=s3ctx,
        block_polygons=block_polygons,
        use_exiftool=use_exiftool,
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        block_bounds=block_bounds,
        folder_density=folder_density,
        force_sidecar_and_metadata=force_sidecar_and_metadata,
        progress=progress,
    )

    set_record = SET_REPORTS.build_set_report_record(
        unsorted_root,
        media_set,
        assignments,
        build_set_date_info(
            media_set,
            fallback_date,
            unsorted_root,
            inventory,
            media_metadata,
            s3ctx,
            use_exiftool=use_exiftool,
            exiftool_cmd=exiftool_cmd,
            s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
            ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
        ),
        block_order=block_order,
    )
    REPORTING.append_report_set(report_text_path, set_record)
    progress.processed_sets += 1
    progress.current_file = None
    progress.write(
        status="running",
        phase="processing_sets",
        message="set complete",
    )
    return set_record


def process_discovered_sets(
    discovered_sets: list[MediaSet],
    *,
    unsorted_root: Path,
    report_text_path: Path,
    fallback_date: str,
    max_files_per_set: int,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    use_exiftool: bool,
    exiftool_cmd: str,
    sample_every: int,
    max_points: int,
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None,
    folder_density: int,
    force_sidecar_and_metadata: bool,
    inventory: dict[str, dict[str, Any]],
    media_metadata: dict[str, dict[str, Any]],
    block_order: dict[str, int] | None,
    progress: SorterProgressTracker,
) -> list[dict[str, Any]]:
    set_reports: list[dict[str, Any]] = []
    progress.write(
        status="running",
        phase="processing_sets",
        message=f"discovered {progress.total_sets} sets",
    )

    for media_set in discovered_sets:
        set_reports.append(
            process_media_set_for_report(
                media_set,
                unsorted_root=unsorted_root,
                report_text_path=report_text_path,
                fallback_date=fallback_date,
                max_files_per_set=max_files_per_set,
                s3ctx=s3ctx,
                block_polygons=block_polygons,
                use_exiftool=use_exiftool,
                exiftool_cmd=exiftool_cmd,
                sample_every=sample_every,
                max_points=max_points,
                block_bounds=block_bounds,
                folder_density=folder_density,
                force_sidecar_and_metadata=force_sidecar_and_metadata,
                inventory=inventory,
                media_metadata=media_metadata,
                block_order=block_order,
                progress=progress,
            )
        )

    return set_reports


def load_block_context(
    kml_dir: Path,
) -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    block_polygons = GPS_PARSING.parse_kml_polygons(kml_dir)
    if not block_polygons:
        raise SystemExit(f"No usable KML polygons found in: {kml_dir}")
    return (
        block_polygons,
        GPS_PARSING.build_block_bounds(block_polygons),
        {block_name: idx for idx, block_name in enumerate(block_polygons)},
    )


def prepare_sorter_inventory(
    unsorted_root: Path,
    *,
    previous_report: dict[str, Any] | None,
    s3ctx: S3Context | None,
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, Any],
    dict[str, list[dict[str, Any]]],
]:
    if s3ctx is not None:
        inventory = SCAN_INVENTORY.build_s3_inventory(s3ctx)
    else:
        inventory = SCAN_INVENTORY.build_local_inventory(
            unsorted_root,
            iso_utc_from_mtime=RUNTIME.iso_utc_from_mtime,
        )

    media_metadata = load_media_metadata_cache(
        previous_report,
        inventory,
        s3ctx,
        s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
    )
    tree = SCAN_INVENTORY.build_inventory_tree(inventory)
    changes = SCAN_INVENTORY.diff_inventory(
        previous_report.get("inventory") if previous_report else None,
        inventory,
    )
    return inventory, media_metadata, tree, changes


def discover_sorter_media_sets(
    unsorted_root: Path,
    *,
    max_sets: int,
    source_args: list[str],
    s3ctx: S3Context | None,
) -> list[MediaSet]:
    return discover_media_sets_for_source(
        unsorted_root,
        s3ctx=s3ctx,
        max_sets=max_sets,
        include_sources=RUNTIME.resolve_sorter_sources(source_args),
    )


def main() -> int:
    args = RUNTIME.parse_args()

    input_context = RUNTIME.resolve_sorter_input_context(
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

    output_paths = RUNTIME.resolve_output_paths(
        args,
        unsorted_root=unsorted_root,
        s3_mode=s3_mode,
    )
    progress = SorterProgressTracker(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date=args.date,
        source=RUNTIME.build_source_payload(unsorted_root, s3ctx),
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
    )
    sample_every = max(1, args.sample_density)
    max_points = max(0, args.max_points_per_file)

    try:
        previous_report = SCAN_INVENTORY.load_json_report(output_paths.previous_json_path)

        # Clear and seed the report immediately so progress is visible from the start.
        REPORTING.write_report_header(output_paths.report_text_path, unsorted_root, None)
        progress.write(
            status="running",
            phase="startup",
            message="initializing sorter run",
        )

        block_polygons, block_bounds, block_order = load_block_context(kml_dir)

        exiftool_runtime = RUNTIME.resolve_exiftool_runtime(
            args.exiftool,
            disable_exiftool=args.no_exiftool,
        )
        exiftool_path = exiftool_runtime.path
        use_exiftool = exiftool_runtime.enabled

        max_sets = args.max_sets if args.max_sets > 0 else args.max_folders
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
        REPORTING.write_report_header(
            output_paths.report_text_path,
            unsorted_root,
            progress.total_sets,
        )

        with output_paths.report_text_path.open("a", encoding="utf-8") as handle:
            handle.write(f"Discovered sets: {len(discovered_sets)}\n\n")
            handle.flush()

        set_reports = process_discovered_sets(
            discovered_sets,
            unsorted_root=unsorted_root,
            report_text_path=output_paths.report_text_path,
            fallback_date=args.date,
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
