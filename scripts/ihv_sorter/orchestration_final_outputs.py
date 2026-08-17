"""Final report output helpers for sorter orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import S3Context, SorterOutputPaths
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker
from scripts.ihv_sorter.reporting_io import append_change_summary
from scripts.ihv_sorter.reporting_payload import (
    build_json_report_payload,
    collect_discrepancy_notes,
    previous_generated_at_from_report,
)
from scripts.ihv_sorter.reporting_paths import build_source_payload
from scripts.ihv_sorter.scan_inventory_reports import inventory_counts
from scripts.ihv_sorter.set_reuse import count_reused_set_reports
from scripts.json_helpers import write_json as _write_json


@dataclass(frozen=True)
class FinalSorterOutputRequest:
    """Resolved state needed to emit final sorter outputs.

    Attributes:
        output_paths: Resolved report and progress paths for the current run.
        progress: Progress tracker to update before and after final writes.
        previous_report: Previous JSON report payload, when available.
        changes: Inventory diff payload.
        unsorted_root: Root directory for unsorted media.
        run_date: Current run date string.
        inventory: Final inventory payload keyed by relative path.
        tree: Inventory tree payload.
        set_reports: Structured set records produced for the run.
        s3ctx: Optional S3 context describing remote source state.
        media_metadata: Cached media metadata included for S3 runs.
    """

    output_paths: SorterOutputPaths
    progress: SorterProgressTracker
    previous_report: dict[str, Any] | None
    changes: dict[str, list[dict[str, Any]]]
    unsorted_root: Path
    run_date: str
    inventory: dict[str, dict[str, Any]]
    tree: dict[str, Any]
    set_reports: list[dict[str, Any]]
    s3ctx: S3Context | None
    media_metadata: dict[str, dict[str, Any]]


def write_final_sorter_outputs(request: FinalSorterOutputRequest) -> None:
    """Write the final plaintext, JSON, and progress outputs for a run.

    Args:
        request: Final output request containing resolved run state and report payloads.
    """

    request.progress.write(
        status="running",
        phase="writing_summary",
        message="writing final report outputs",
    )
    append_change_summary(
        request.output_paths.report_text_path,
        request.changes,
        previous_generated_at_from_report(request.previous_report),
        collect_discrepancy_notes(request.set_reports),
        reused_sets=count_reused_set_reports(request.set_reports),
    )
    _write_json(
        request.output_paths.json_report_path,
        build_json_report_payload(
            request.unsorted_root,
            run_date=request.run_date,
            report_text_path=request.output_paths.report_text_path,
            inventory_summary=inventory_counts(request.inventory),
            inventory=request.inventory,
            tree=request.tree,
            changes=request.changes,
            set_reports=request.set_reports,
            processed_sets=request.progress.processed_sets,
            source=build_source_payload(request.unsorted_root, request.s3ctx),
            media_metadata=request.media_metadata,
        ),
        create_parents=True,
        ensure_ascii=False,
    )
    request.progress.write(
        status="completed",
        phase="completed",
        message="final report written",
    )


__all__ = [
    "FinalSorterOutputRequest",
    "write_final_sorter_outputs",
]
