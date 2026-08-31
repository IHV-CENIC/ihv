"""Pure JSON report payload helpers for the unsorted-media sorter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.field_extraction import as_dict, text_field
from scripts.ihv_sorter.set_reuse import count_reused_set_reports
from scripts.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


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
    reused_sets = count_reused_set_reports(set_reports)
    payload: dict[str, Any] = {
        "schema_version": 3,
        "generated_at": _utc_now_iso_offset(),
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
            "fresh_sets": max(0, processed_sets - reused_sets),
            "reused_sets": reused_sets,
        },
    }
    if source.get("mode") == "s3":
        payload["media_metadata"] = media_metadata
    return payload


__all__ = [
    "build_json_report_payload",
    "collect_discrepancy_notes",
    "previous_generated_at_from_report",
]
