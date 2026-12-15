#!/usr/bin/env python3
"""Assign unsorted media to IHV blocks using GPS metadata and live PostGIS polygons.

Set semantics:
- I360: each video file is its own set.
- M3M: each immediate subfolder is a set; each image/video in that set is assigned.
- MINI: files sharing a DJI timestamp/index filename token form one logical set, so one
  subfolder can contain multiple Mini video sets.
- Other sources: each media-containing folder is treated as a set.

Outputs a report named `SORTED <date>.txt` by default.

This module owns one sorter run. ``main`` resolves the run setup, loads the block context,
prepares the inventory, discovers the media sets, and builds the GPS settings with the steps
below. ``set_processing`` then processes each set, and ``run_outputs`` writes the reports.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import shutil
import sys
from typing import Any

from ingestion.catalog.live.postgis_reference import load_postgis_block_polygons
from ingestion.sorter.gps.assignment_sets import GpsAssignmentSettings
from ingestion.sorter.models import MediaSet, S3Context, SorterInputContext
from ingestion.sorter.reports.paths import build_source_payload, resolve_output_paths
from ingestion.sorter.reports.run_outputs import SorterRunOutputs
from ingestion.sorter.runtime_s3 import resolve_sorter_input_context
from ingestion.sorter.s3_media_localization import s3_key_from_rel
from ingestion.sorter.scan.discovery_local import discover_local_media_sets
from ingestion.sorter.scan.discovery_s3 import discover_s3_media_sets
from ingestion.sorter.scan.inventory import build_local_inventory, build_s3_inventory
from ingestion.sorter.scan.inventory_reports import build_inventory_tree, diff_inventory
from ingestion.sorter.set_dates.cache import load_media_metadata_cache
from ingestion.sorter.set_processing import (
    SorterSetProcessingRequest,
    process_discovered_sets,
)
from ingestion.sorter.set_reuse import count_reused_set_reports
from ingestion.sorter.sorter_cli import parse_args
from ingestion.spatial.blocks.polygon_lookup import build_block_bounds


_DEFAULT_SOURCES = frozenset({"i360", "m3m", "mini"})


@dataclass(frozen=True)
class SorterRunSetup:
    """Resolved input, output, and progress state for one sorter run.

    Attributes:
        input_context: Local or S3-backed input context for the run.
        outputs: Report and progress owner initialized with source and output metadata.
    """

    input_context: SorterInputContext
    outputs: SorterRunOutputs


def resolve_sorter_run_setup(args: argparse.Namespace) -> SorterRunSetup:
    """Resolve input context, output paths, and progress tracking for a run.

    Args:
        args: Parsed sorter CLI arguments.

    Returns:
        Resolved run setup consumed by ``main``.

    Raises:
        SystemExit: If the local unsorted root is missing.
    """
    input_context = resolve_sorter_input_context(
        args.unsorted_root,
        s3_endpoint_url=args.s3_endpoint_url,
    )
    unsorted_root = input_context.unsorted_root
    if not input_context.s3_mode and not unsorted_root.is_dir():
        raise SystemExit(f"Unsorted root not found: {unsorted_root}")

    output_paths = resolve_output_paths(
        args,
        unsorted_root=unsorted_root,
        s3_mode=input_context.s3_mode,
    )
    outputs = SorterRunOutputs(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date=args.date,
        source=build_source_payload(unsorted_root, input_context.s3ctx),
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
        previous_json_path=output_paths.previous_json_path,
        s3ctx=input_context.s3ctx,
    )
    return SorterRunSetup(input_context=input_context, outputs=outputs)


def load_block_context() -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    """Load current vineyard-block polygons, bounds, and ordering from PostGIS.

    The fixed typed PostGIS query excludes UgCS mission envelopes before this block-only
    context is built.
    """
    block_polygons = load_postgis_block_polygons()
    if not block_polygons:
        raise SystemExit("No usable vineyard-block polygons found in PostGIS")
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
    """Build the inventory payloads of one sorter run.

    Args:
        unsorted_root: Local root used for filesystem inventory scans.
        previous_report: Optional previous JSON report used for metadata reuse and diffing.
        s3ctx: Optional S3 context. When present, inventory comes from S3 object
            metadata.

    Returns:
        The inventory, media metadata cache, inventory tree, and diff changes.
    """
    if s3ctx is not None:
        inventory = build_s3_inventory(s3ctx)
    else:
        inventory = build_local_inventory(unsorted_root)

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


def discover_sorter_media_sets(
    unsorted_root: Path,
    *,
    max_sets: int,
    source_args: list[str],
    s3ctx: S3Context | None,
) -> list[MediaSet]:
    """Discover the media sets the sorter should process, from S3 or the local root.

    Args:
        unsorted_root: Root directory for unsorted media.
        max_sets: Maximum number of sets to return. A negative value means none.
        source_args: Repeatable ``--source`` values. No value means every camera source.
        s3ctx: Optional S3 context for remote discovery.

    Returns:
        Discovered media sets in scan order.
    """
    include_sources = {source.strip().lower() for source in source_args if source.strip()}
    include_sources = include_sources or set(_DEFAULT_SOURCES)
    if s3ctx is not None:
        return discover_s3_media_sets(
            s3ctx,
            max_sets=max(0, max_sets),
            include_sources=include_sources,
        )
    return discover_local_media_sets(
        unsorted_root,
        max_sets=max(0, max_sets),
        include_sources=include_sources,
    )


def build_gps_assignment_settings(
    args: argparse.Namespace,
    *,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> GpsAssignmentSettings:
    """Build the GPS assignment settings for one sorter run.

    ExifTool comes from ``--exiftool`` or ``PATH``. Without it, or with ``--no-exiftool``,
    the run uses sidecar metadata only and says so on stderr.

    Args:
        args: Parsed sorter CLI arguments.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed block polygons keyed by block name.
        block_bounds: Precomputed block bounds used by point-in-polygon checks.

    Returns:
        GPS assignment settings with ExifTool state and sampling limits normalized.
    """
    exiftool_path = args.exiftool or shutil.which("exiftool")
    if args.no_exiftool:
        print(
            "INFO: embedded metadata disabled via --no-exiftool; using sidecar metadata only",
            file=sys.stderr,
        )
    elif exiftool_path is None:
        print(
            "WARN: exiftool not available in PATH; using sidecar metadata only",
            file=sys.stderr,
        )
    return GpsAssignmentSettings(
        s3ctx=s3ctx,
        block_polygons=block_polygons,
        use_exiftool=(not args.no_exiftool) and exiftool_path is not None,
        exiftool_cmd=exiftool_path or "exiftool",
        sample_every=max(1, args.sample_density),
        max_points=max(0, args.max_points_per_file),
        block_bounds=block_bounds,
        folder_density=args.folder_density,
        force_sidecar_and_metadata=args.force_sidecar_and_metadata,
    )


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
    outputs = run_setup.outputs

    try:
        previous_report = outputs.initialize()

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

        outputs.record_discovery(len(discovered_sets))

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
                default_date=args.date,
                max_files_per_set=args.max_files_per_set,
                gps_settings=gps_settings,
                inventory=inventory,
                media_metadata=media_metadata,
                block_order=block_order,
                outputs=outputs,
            ),
            previous_report=previous_report,
        )

        outputs.finish(
            changes=changes,
            inventory=inventory,
            tree=tree,
            set_reports=set_reports,
            media_metadata=media_metadata,
        )

        print(f"WROTE {outputs.report_text_path}")
        print(f"JSON {outputs.json_report_path}")
        print(f"SETS {outputs.processed_sets}")
        print(f"REUSED {count_reused_set_reports(set_reports)}")
        return 0
    except Exception as exc:
        try:
            outputs.write(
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
