"""Run-scoped progress, setup, and finalization helpers for the sorter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ihv_sorter.gps_localization import s3_key_from_rel
from ihv_sorter.kml_blocks import build_block_bounds
from map.ingestion.spatial_kml import parse_kml_polygons
from ihv_sorter.models import S3Context, SorterOutputPaths
from ihv_sorter.reporting_io import (
    append_change_summary,
    write_json_report,
    write_progress_update,
)
from ihv_sorter.reporting_payload import (
    build_json_report_payload,
    collect_discrepancy_notes,
    previous_generated_at_from_report,
)
from ihv_sorter.reporting_paths import build_source_payload
from ihv_sorter.runtime import iso_utc_from_mtime
from ihv_sorter.scan_inventory import (
    build_local_inventory,
    build_s3_inventory,
)
from ihv_sorter.scan_inventory_reports import (
    build_inventory_tree,
    diff_inventory,
    inventory_counts,
)
from ihv_sorter.set_reuse import count_reused_set_reports
from ihv_sorter.set_date_resolution import load_media_metadata_cache


@dataclass
class SorterProgressTracker:
    """Progress tracker passed through sorter orchestration steps."""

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
        """Write the current progress heartbeat to disk."""
        write_progress_update(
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
    """Write the final plaintext, JSON, and progress outputs for a run."""
    progress.write(
        status="running",
        phase="writing_summary",
        message="writing final report outputs",
    )
    append_change_summary(
        output_paths.report_text_path,
        changes,
        previous_generated_at_from_report(previous_report),
        collect_discrepancy_notes(set_reports),
        reused_sets=count_reused_set_reports(set_reports),
    )
    write_json_report(
        output_paths.json_report_path,
        build_json_report_payload(
            unsorted_root,
            run_date=run_date,
            report_text_path=output_paths.report_text_path,
            inventory_summary=inventory_counts(inventory),
            inventory=inventory,
            tree=tree,
            changes=changes,
            set_reports=set_reports,
            processed_sets=progress.processed_sets,
            source=build_source_payload(unsorted_root, s3ctx),
            media_metadata=media_metadata,
        ),
    )
    progress.write(
        status="completed",
        phase="completed",
        message="final report written",
    )


def load_block_context(
    kml_dir: Path,
) -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    """Load block polygons, bounds, and block ordering from the KML directory."""
    block_polygons = parse_kml_polygons(kml_dir)
    if not block_polygons:
        raise SystemExit(f"No usable KML polygons found in: {kml_dir}")
    return (
        block_polygons,
        build_block_bounds(block_polygons),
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
    """Build the inventory, cache, tree, and diff payloads for a run."""
    if s3ctx is not None:
        inventory = build_s3_inventory(s3ctx)
    else:
        inventory = build_local_inventory(
            unsorted_root,
            iso_utc_from_mtime=iso_utc_from_mtime,
        )

    media_metadata = load_media_metadata_cache(
        previous_report,
        inventory,
        s3ctx,
        s3_key_from_rel=s3_key_from_rel,
    )
    tree = build_inventory_tree(inventory)
    changes = diff_inventory(
        previous_report.get("inventory") if previous_report else None,
        inventory,
    )
    return inventory, media_metadata, tree, changes
