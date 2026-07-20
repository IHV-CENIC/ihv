"""Run setup helpers for sorter orchestration."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from scripts.ihv_sorter.models import SorterInputContext, SorterOutputPaths
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker
from scripts.ihv_sorter.reporting_paths import build_source_payload, resolve_output_paths
from scripts.ihv_sorter.runtime import validate_sorter_paths
from scripts.ihv_sorter.runtime_s3 import resolve_sorter_input_context


@dataclass(frozen=True)
class SorterRunSetup:
    """Resolved input, output, and progress state for one sorter run.

    Attributes:
        input_context: Local or S3-backed input context for the run.
        boundary_source: Resolved KMZ, KML, or directory boundary source.
        output_paths: Report and progress output paths selected for the run.
        progress: Progress tracker initialized with source and output metadata.
    """

    input_context: SorterInputContext
    boundary_source: Path
    output_paths: SorterOutputPaths
    progress: SorterProgressTracker


def resolve_sorter_run_setup(args: argparse.Namespace) -> SorterRunSetup:
    """Resolve input context, output paths, and progress tracking for a run.

    Args:
        args: Parsed sorter CLI arguments.

    Returns:
        Resolved run setup consumed by the sorter entrypoint.

    Raises:
        SystemExit: If the local unsorted root or boundary source is missing.
    """
    input_context = resolve_sorter_input_context(
        args.unsorted_root,
        s3_endpoint_url=args.s3_endpoint_url,
    )
    unsorted_root = input_context.unsorted_root
    boundary_source = args.boundary_source.resolve()
    validate_sorter_paths(
        unsorted_root=unsorted_root,
        boundary_source=boundary_source,
        s3_mode=input_context.s3_mode,
    )

    output_paths = resolve_output_paths(
        args,
        unsorted_root=unsorted_root,
        s3_mode=input_context.s3_mode,
    )
    progress = SorterProgressTracker(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date=args.date,
        source=build_source_payload(unsorted_root, input_context.s3ctx),
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
    )
    return SorterRunSetup(
        input_context=input_context,
        boundary_source=boundary_source,
        output_paths=output_paths,
        progress=progress,
    )


__all__ = [
    "SorterRunSetup",
    "resolve_sorter_run_setup",
]
