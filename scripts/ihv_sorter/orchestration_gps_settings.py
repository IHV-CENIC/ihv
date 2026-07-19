"""GPS assignment settings helpers for sorter orchestration."""

from __future__ import annotations

import argparse

from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
from scripts.ihv_sorter.models import S3Context
from scripts.ihv_sorter.runtime import resolve_exiftool_runtime


def build_gps_assignment_settings(
    args: argparse.Namespace,
    *,
    s3ctx: S3Context | None,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> GpsAssignmentSettings:
    """Build the GPS assignment settings for one sorter run.

    Args:
        args: Parsed sorter CLI arguments.
        s3ctx: Optional S3 context used to localize remote media.
        block_polygons: Parsed KML block polygons keyed by block name.
        block_bounds: Precomputed block bounds used by point-in-polygon checks.

    Returns:
        GPS assignment settings with exiftool state and sampling limits normalized.
    """
    exiftool_runtime = resolve_exiftool_runtime(
        args.exiftool,
        disable_exiftool=args.no_exiftool,
    )
    return GpsAssignmentSettings(
        s3ctx=s3ctx,
        block_polygons=block_polygons,
        use_exiftool=exiftool_runtime.enabled,
        exiftool_cmd=exiftool_runtime.path or "exiftool",
        sample_every=max(1, args.sample_density),
        max_points=max(0, args.max_points_per_file),
        block_bounds=block_bounds,
        folder_density=args.folder_density,
        force_sidecar_and_metadata=args.force_sidecar_and_metadata,
    )


__all__ = ["build_gps_assignment_settings"]
