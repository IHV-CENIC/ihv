"""Initial plaintext and progress output helpers for sorter runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import SorterOutputPaths
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker
from scripts.ihv_sorter.reporting_io import write_report_header
from scripts.ihv_sorter.scan_inventory_reports import load_json_report


def initialize_sorter_outputs(
    output_paths: SorterOutputPaths,
    *,
    progress: SorterProgressTracker,
    unsorted_root: Path,
) -> dict[str, Any] | None:
    """Load prior JSON state and seed startup report outputs.

    Args:
        output_paths: Resolved report, JSON, and progress paths for the current run.
        progress: Progress tracker to write after the plaintext header is seeded.
        unsorted_root: Root directory displayed in the plaintext report header.

    Returns:
        Previous JSON report payload, when one is available.
    """
    previous_report = load_json_report(output_paths.previous_json_path)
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
    return previous_report


def write_discovered_sets_output(
    report_text_path: Path,
    *,
    unsorted_root: Path,
    discovered_count: int,
) -> None:
    """Rewrite the plaintext header once the discovered-set count is known.

    Args:
        report_text_path: Plaintext report path to rewrite.
        unsorted_root: Root directory displayed in the plaintext report header.
        discovered_count: Number of sets discovered for the current run.
    """
    write_report_header(report_text_path, unsorted_root, discovered_count)
    with report_text_path.open("a", encoding="utf-8") as handle:
        handle.write(f"Discovered sets: {discovered_count}\n\n")
        handle.flush()


__all__ = [
    "initialize_sorter_outputs",
    "write_discovered_sets_output",
]
