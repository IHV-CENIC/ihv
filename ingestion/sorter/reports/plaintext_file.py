"""Write plaintext reports for the unsorted-media sorter.

This module owns report headers, set appends and change summaries.
The run output lifecycle owner handles heartbeats and JSON report construction.

The complete set renderer is consumed privately. This module's public surface is limited to
plaintext report operations.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from ingestion.sorter.reports.plaintext import (
    build_set_report_lines as _build_set_report_lines,
)


def write_report_header(
    report_path: Path,
    unsorted_root: Path,
    total_sets: int | None,
) -> None:
    """Write the opening header for the plaintext report.

    Args:
        report_path: Path to the plaintext report file.
        unsorted_root: Root directory for unsorted media.
        total_sets: Total number of sets, if known.

    Returns:
        ``None``. The function creates or truncates the plaintext report and writes its header.
    """
    report_path.parent.mkdir(parents=True, exist_ok=True)

    started_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with report_path.open("w", encoding="utf-8") as handle:
        # Opening with mode="w" clears any pre-existing file contents.
        handle.write(f"SORTED {started_at}\n\n")
        handle.write(f"Unsorted root: {unsorted_root}\n")
        if total_sets is None:
            handle.write("Sets analyzed: pending\n\n")
        else:
            handle.write(f"Sets analyzed: {total_sets}\n\n")
        handle.flush()


def append_report_set(
    report_path: Path,
    set_record: dict[str, Any],
) -> None:
    """Append one set report to the plaintext report file.

    Args:
        report_path: Path to the plaintext report file.
        set_record: Structured set report payload.

    Returns:
        ``None``. The function appends one rendered set block to the plaintext report.
    """
    with report_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(_build_set_report_lines(set_record)))
        handle.write("\n\n")
        handle.flush()


def append_change_summary(
    report_path: Path,
    changes: dict[str, list[dict[str, Any]]],
    previous_generated_at: str | None,
    discrepancies: list[str],
    reused_sets: int = 0,
) -> None:
    """Append a change summary section to the plaintext report.

    Args:
        report_path: Path to the plaintext report file.
        changes: Inventory diff payload.
        previous_generated_at: Timestamp of the previous JSON report, if any.
        discrepancies: Human-readable discrepancy notes.
        reused_sets: Number of unchanged set reports copied from the previous JSON.

    Returns:
        ``None``. The function appends a change-summary block to the plaintext report.
    """
    with report_path.open("a", encoding="utf-8") as handle:
        handle.write("Changes since last scan:\n")
        if not previous_generated_at:
            handle.write(
                "  - No previous JSON report found; baseline created from this run.\n\n"
            )
            handle.flush()
            return

        handle.write(f"Previous JSON report: {previous_generated_at}\n")
        handle.write(f"Added entries: {len(changes['added'])}\n")
        handle.write(f"Changed entries: {len(changes['changed'])}\n")
        handle.write(f"Deleted entries: {len(changes['deleted'])}\n")
        handle.write(f"Reused unchanged sets: {reused_sets}\n")

        if discrepancies:
            handle.write("Discrepancies from this scan:\n")
            for note in discrepancies:
                handle.write(f"  - {note}\n")

        handle.write("\n")
        handle.flush()


__all__ = [
    "append_change_summary",
    "append_report_set",
    "write_report_header",
]

# End of module.
