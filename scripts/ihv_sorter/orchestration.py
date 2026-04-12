"""Orchestration helpers for the unsorted-media sorter entrypoint."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ihv_sorter import gps_assignment as GPS_ASSIGNMENT
from ihv_sorter import gps_localization as GPS_LOCALIZATION
from ihv_sorter import gps_parsing as GPS_PARSING
from ihv_sorter import reporting as REPORTING
from ihv_sorter import runtime as RUNTIME
from ihv_sorter import scan_discovery as SCAN_DISCOVERY
from ihv_sorter import scan_inventory as SCAN_INVENTORY
from ihv_sorter import set_reports as SET_REPORTS
from ihv_sorter.models import MediaSet, S3Context, SorterOutputPaths
from ihv_sorter.set_date_cache import load_media_metadata_cache
from ihv_sorter.set_date_resolution import build_set_date_info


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
        REPORTING.write_progress_update(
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
            source=REPORTING.build_source_payload(unsorted_root, s3ctx),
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


__all__ = [
    "GPS_ASSIGNMENT",
    "GPS_LOCALIZATION",
    "GPS_PARSING",
    "REPORTING",
    "SCAN_DISCOVERY",
    "SCAN_INVENTORY",
    "SET_REPORTS",
    "SorterProgressTracker",
    "discover_media_sets_for_source",
    "discover_sorter_media_sets",
    "load_block_context",
    "load_media_metadata_cache",
    "media_files_for_analysis",
    "prepare_sorter_inventory",
    "process_discovered_sets",
    "process_media_set_for_report",
    "write_final_sorter_outputs",
]
