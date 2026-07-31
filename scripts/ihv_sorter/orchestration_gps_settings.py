"""GPS assignment settings helpers for sorter orchestration."""

from __future__ import annotations

import argparse
import shutil
import sys

from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
from scripts.ihv_sorter.models import S3Context


def _resolve_exiftool_runtime(
    exiftool_arg: str | None,
    *,
    disable_exiftool: bool,
) -> tuple[str, bool]:
    """Resolve the ExifTool command and whether embedded extraction is enabled.

    Args:
        exiftool_arg: Explicit executable path supplied by the CLI.
        disable_exiftool: Whether the caller requested sidecar-only operation.

    Returns:
        The command label and enabled state for GPS assignment.
    """

    exiftool_path = exiftool_arg or shutil.which("exiftool")
    if disable_exiftool:
        print(
            "INFO: embedded metadata disabled via --no-exiftool; using sidecar metadata only",
            file=sys.stderr,
        )
    elif exiftool_path is None:
        print(
            "WARN: exiftool not available in PATH; using sidecar metadata only",
            file=sys.stderr,
        )
    return exiftool_path or "exiftool", (not disable_exiftool) and exiftool_path is not None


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
    exiftool_command, use_exiftool = _resolve_exiftool_runtime(
        args.exiftool,
        disable_exiftool=args.no_exiftool,
    )
    return GpsAssignmentSettings(
        s3ctx=s3ctx,
        block_polygons=block_polygons,
        use_exiftool=use_exiftool,
        exiftool_cmd=exiftool_command,
        sample_every=max(1, args.sample_density),
        max_points=max(0, args.max_points_per_file),
        block_bounds=block_bounds,
        folder_density=args.folder_density,
        force_sidecar_and_metadata=args.force_sidecar_and_metadata,
    )


__all__ = ["build_gps_assignment_settings"]
