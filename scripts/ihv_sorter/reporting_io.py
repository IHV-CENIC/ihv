"""Plaintext and JSON report writing helpers for the unsorted-media sorter.

This module owns the filesystem-facing pieces of sorter reporting, including heartbeat updates,
plaintext report writes, and serialized JSON payload emission.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from ihv_sorter import reporting as REPORTING_TEXT
from ihv_sorter.field_extraction import as_dict, text_field


def write_progress_update(
    progress_path: Path,
    *,
    status: str,
    phase: str,
    unsorted_root: Path,
    run_date: str,
    processed_sets: int,
    total_sets: int | None,
    source: dict[str, Any],
    report_text_path: Path,
    json_report_path: Path,
    current_set: str | None = None,
    current_file: str | None = None,
    message: str | None = None,
) -> None:
    """Write a heartbeat payload and emit a one-line progress update.

    Args:
        progress_path: Path to the JSON heartbeat file.
        status: Current progress status.
        phase: Current progress phase.
        unsorted_root: Root directory for unsorted media.
        run_date: Current run date.
        processed_sets: Number of processed sets so far.
        total_sets: Total number of sets, if known.
        source: Source payload describing the current run.
        report_text_path: Path to the plaintext report.
        json_report_path: Path to the JSON report.
        current_set: Optional current set identifier.
        current_file: Optional current file name.
        message: Optional human-readable status message.

    Returns:
        ``None``. The function updates the heartbeat JSON file and prints a progress line.
    """
    payload: dict[str, Any] = {
        "status": status,
        "phase": phase,
        "heartbeat_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "run_date": run_date,
        "unsorted_root": str(unsorted_root),
        "processed_sets": processed_sets,
        "total_sets": total_sets,
        "report_text_path": str(report_text_path),
        "json_report_path": str(json_report_path),
        "source": source,
    }
    if current_set is not None:
        payload["current_set"] = current_set
    if current_file is not None:
        payload["current_file"] = current_file
    if message is not None:
        payload["message"] = message

    write_json_report(progress_path, payload)

    total_sets_text = str(total_sets) if total_sets is not None else "?"
    parts = [
        "HEARTBEAT",
        f"status={status}",
        f"phase={phase}",
        f"processed={processed_sets}/{total_sets_text}",
    ]
    if current_set:
        parts.append(f"set={current_set}")
    if current_file:
        parts.append(f"file={current_file}")
    if message:
        parts.append(f"message={message}")
    print(" ".join(parts), flush=True)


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
        handle.write("\n".join(REPORTING_TEXT.build_set_report_lines(set_record)))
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


def previous_generated_at_from_report(previous_report: dict[str, Any] | None) -> str | None:
    """Extract the previous generated-at timestamp from a report payload.

    Args:
        previous_report: Prior JSON report payload, if available.

    Returns:
        The previous generated-at timestamp or ``None``.
    """
    if previous_report is None:
        return None
    return str(previous_report.get("generated_at") or "") or None


def collect_discrepancy_notes(set_reports: list[dict[str, Any]]) -> list[str]:
    """Collect discrepancy notes from the set report payloads.

    Args:
        set_reports: List of structured set report payloads.

    Returns:
        A list of non-empty discrepancy notes.
    """
    notes: list[str] = []
    for set_report in set_reports:
        if str(set_report.get("status") or "").lower() == "failed":
            error_text = str(set_report.get("error") or "").strip()
            if error_text:
                notes.append(f"Set {set_report.get('set', 'UNKNOWN')} failed: {error_text}")
            continue

        set_created_info = as_dict(set_report.get("set_created"))
        note = text_field(set_created_info, "discrepancy_note")
        if note:
            notes.append(note)
    return notes


def build_json_report_payload(
    unsorted_root: Path,
    *,
    run_date: str,
    report_text_path: Path,
    inventory_summary: dict[str, int],
    inventory: dict[str, dict[str, Any]],
    tree: dict[str, Any],
    changes: dict[str, list[dict[str, Any]]],
    set_reports: list[dict[str, Any]],
    processed_sets: int,
    source: dict[str, Any],
    media_metadata: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the JSON payload for the unsorted-media report.

    Args:
        unsorted_root: Root directory for unsorted media.
        run_date: Current run date.
        report_text_path: Path to the plaintext report file.
        inventory_summary: Inventory summary counts.
        inventory: Inventory data keyed by relative path.
        tree: Inventory tree payload.
        changes: Inventory diff payload.
        set_reports: Structured set report payloads.
        processed_sets: Number of processed sets.
        source: Source payload describing the current run.
        media_metadata: Cached media metadata for S3 runs.

    Returns:
        A serializable JSON payload.
    """
    payload: dict[str, Any] = {
        "schema_version": 3,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "unsorted_root": str(unsorted_root),
        "run_date": run_date,
        "report_text_path": str(report_text_path),
        "inventory_summary": inventory_summary,
        "inventory": inventory,
        "tree": tree,
        "changes": changes,
        "sets": set_reports,
        "processed_sets": processed_sets,
        "source": source,
        "processing_summary": {
            "total_sets": len(set_reports),
            "handled_sets": processed_sets,
            "fresh_sets": max(0, processed_sets - count_reused_set_reports(set_reports)),
            "reused_sets": count_reused_set_reports(set_reports),
        },
    }
    if source.get("mode") == "s3":
        payload["media_metadata"] = media_metadata
    return payload


def write_json_report(report_path: Path, payload: dict[str, Any]) -> None:
    """Write the JSON report payload to disk.

    Args:
        report_path: Path to the JSON report file.
        payload: JSON-serializable payload to write.

    Returns:
        ``None``. The function serializes ``payload`` to ``report_path``.
    """
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def count_reused_set_reports(set_reports: list[dict[str, Any]]) -> int:
    """Count set reports copied from a previous sorter JSON payload."""
    return sum(1 for report in set_reports if report.get("reused_from_previous_report"))


__all__ = [
    "append_change_summary",
    "append_report_set",
    "build_json_report_payload",
    "collect_discrepancy_notes",
    "count_reused_set_reports",
    "previous_generated_at_from_report",
    "write_json_report",
    "write_progress_update",
    "write_report_header",
]

# End of module.
