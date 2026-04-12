"""Plaintext and JSON report helpers for the unsorted-media sorter."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any


def write_report_header(
    report_path: Path,
    unsorted_root: Path,
    total_sets: int | None,
) -> None:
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


def build_set_created_hint_line(
    label: str,
    value: str,
    *,
    file_name: str = "",
    source: str = "",
) -> str | None:
    if not value:
        return None

    parts = [value]
    if file_name:
        parts.append(f"from {file_name}")
    if source:
        parts.append(f"via {source}")
    return f"{label}: {' | '.join(parts)}"


def build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    set_created = set_record.get("set_created")
    set_created_info = set_created if isinstance(set_created, dict) else {}
    resolved_via = str(set_created_info.get("resolved_via") or "")
    if resolved_via:
        lines = [f"Set created: {set_record['set_date']} | via {resolved_via}"]
    else:
        lines = [f"Set created: {set_record['set_date']}"]

    metadata_line = build_set_created_hint_line(
        "Set created metadata",
        str(set_created_info.get("metadata_date") or ""),
        file_name=str(set_created_info.get("metadata_file") or ""),
        source=str(set_created_info.get("metadata_source") or ""),
    )
    if metadata_line is not None:
        lines.append(metadata_line)

    filename_line = build_set_created_hint_line(
        "Set created filename hint",
        str(set_created_info.get("filename_date") or ""),
        file_name=str(set_created_info.get("filename_file") or ""),
    )
    if filename_line is not None:
        lines.append(filename_line)

    last_modified_line = build_set_created_hint_line(
        "Set created last-modified hint",
        str(set_created_info.get("last_modified_date") or ""),
        file_name=str(set_created_info.get("last_modified_file") or ""),
        source=str(set_created_info.get("last_modified_source") or ""),
    )
    if last_modified_line is not None:
        lines.append(last_modified_line)

    discrepancy_note = str(set_created_info.get("discrepancy_note") or "")
    if discrepancy_note:
        lines.append(f"Date discrepancy: {discrepancy_note}")
    return lines


def build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
    assignment_stats = set_record.get("assignment_stats")
    if not isinstance(assignment_stats, dict):
        return None

    direct_assignments = int(assignment_stats.get("direct_assignments") or 0)
    inferred_assignments = int(assignment_stats.get("inferred_assignments") or 0)
    unknown_assignments = int(assignment_stats.get("unknown_assignments") or 0)
    return (
        "Assignment evidence: "
        f"{direct_assignments} direct, "
        f"{inferred_assignments} inferred, "
        f"{unknown_assignments} unknown"
    )


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    lines = ["Filename chunks:"]
    for chunk in set_record.get("filename_chunks", []):
        start = str(chunk.get("start") or "")
        end = str(chunk.get("end") or "")
        block = str(chunk.get("block") or "UNKNOWN")
        count = int(chunk.get("count") or 0)
        chunk_dest = str(chunk.get("destination") or "")
        if start == end:
            lines.append(f"  - {start} -> {block} ({count} file) | {chunk_dest}")
        else:
            lines.append(f"  - {start} .. {end} -> {block} ({count} files) | {chunk_dest}")
    return lines


def build_gps_seam_report_line(set_record: dict[str, Any]) -> str | None:
    gps_seam = set_record.get("gps_seam")
    gps_seam_info = gps_seam if isinstance(gps_seam, dict) else {}
    if not gps_seam_info.get("detected"):
        return None

    seam = gps_seam_info.get("seam_transition") or {}
    before_block = str(seam.get("before_block") or "UNKNOWN")
    after_block = str(seam.get("after_block") or "UNKNOWN")
    before_end = str(seam.get("before_end") or "")
    after_start = str(seam.get("after_start") or "")
    line = f"GPS seam detected: {before_block} -> {after_block}"
    if before_end or after_start:
        line += f" between {before_end} and {after_start}"
    return line


def build_video_point_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    point_ranges = set_record.get("video_point_chunks") or []
    if not point_ranges:
        return []

    lines = ["Video point chunks:"]
    for point_range in point_ranges:
        start_idx = int(point_range.get("start") or 0)
        end_idx = int(point_range.get("end") or 0)
        block = str(point_range.get("block") or "UNKNOWN")
        count = int(point_range.get("count") or 0)
        if start_idx == end_idx:
            lines.append(f"  - sample {start_idx} -> {block} ({count} sample)")
        else:
            lines.append(f"  - samples {start_idx}..{end_idx} -> {block} ({count} samples)")
    return lines


def build_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    lines = [f"Set: {set_record['set']}"]
    lines.extend(build_set_created_report_lines(set_record))
    lines.append(f"Assigned blocks: {set_record['assigned_blocks']}")
    lines.append(f"Primary block: {set_record['primary_block']}")
    lines.append(f"Files analyzed: {set_record['files_analyzed']}")

    routing_note = str(set_record.get("routing_note") or "")
    if routing_note:
        lines.append(f"Routing note: {routing_note}")

    assignment_evidence = build_assignment_evidence_line(set_record)
    if assignment_evidence is not None:
        lines.append(assignment_evidence)

    lines.append(f"Destination: {set_record['destination']}")
    lines.extend(build_filename_chunk_report_lines(set_record))

    gps_seam_line = build_gps_seam_report_line(set_record)
    if gps_seam_line is not None:
        lines.append(gps_seam_line)

    lines.extend(build_video_point_chunk_report_lines(set_record))
    return lines


def append_report_set(
    report_path: Path,
    set_record: dict[str, Any],
) -> None:
    with report_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(build_set_report_lines(set_record)))
        handle.write("\n\n")
        handle.flush()


def append_change_summary(
    report_path: Path,
    changes: dict[str, list[dict[str, Any]]],
    previous_generated_at: str | None,
    discrepancies: list[str],
) -> None:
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

        if discrepancies:
            handle.write("Discrepancies from this scan:\n")
            for note in discrepancies:
                handle.write(f"  - {note}\n")

        handle.write("\n")
        handle.flush()


def previous_generated_at_from_report(previous_report: dict[str, Any] | None) -> str | None:
    if previous_report is None:
        return None
    return str(previous_report.get("generated_at") or "") or None


def collect_discrepancy_notes(set_reports: list[dict[str, Any]]) -> list[str]:
    notes: list[str] = []
    for set_report in set_reports:
        set_created = set_report.get("set_created")
        set_created_info = set_created if isinstance(set_created, dict) else {}
        note = str(set_created_info.get("discrepancy_note") or "")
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
    }
    if source.get("mode") == "s3":
        payload["media_metadata"] = media_metadata
    return payload


def write_json_report(report_path: Path, payload: dict[str, Any]) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
