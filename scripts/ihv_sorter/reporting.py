"""Plaintext and JSON report helpers for the unsorted-media sorter."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ihv_sorter.models import S3Context, SorterOutputPaths


def current_report_date() -> str:
    pacific = ZoneInfo("America/Los_Angeles")
    return dt.datetime.now(pacific).date().isoformat()


def disambiguate_output_path(output_path: Path) -> Path:
    if not output_path.exists():
        return output_path

    suffix = output_path.suffix
    stem = output_path.stem
    parent = output_path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem} {counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def resolve_output_paths(
    args: argparse.Namespace,
    *,
    unsorted_root: Path,
    s3_mode: bool,
) -> SorterOutputPaths:
    if args.output is not None:
        output_path = args.output
    elif s3_mode:
        output_path = Path.cwd() / f"SORTED_{args.date}.txt"
    else:
        output_path = unsorted_root / f"SORTED_{args.date}.txt"

    if args.output is None:
        output_path = disambiguate_output_path(output_path)

    if args.json_output is not None:
        json_output_path = args.json_output
    elif s3_mode:
        json_output_path = Path.cwd() / "unsorted_media_report.json"
    else:
        json_output_path = unsorted_root / "unsorted_media_report.json"

    if args.progress_json_output is not None:
        progress_output_path = args.progress_json_output
    elif s3_mode:
        progress_output_path = Path.cwd() / "unsorted_media_progress.json"
    else:
        progress_output_path = output_path.parent / "unsorted_media_progress.json"

    previous_json_path = args.previous_json
    if previous_json_path is None and json_output_path.exists():
        previous_json_path = json_output_path

    return SorterOutputPaths(
        report_text_path=output_path,
        json_report_path=json_output_path,
        progress_report_path=progress_output_path,
        previous_json_path=previous_json_path,
    )


def build_source_payload(
    unsorted_root: Path,
    s3ctx: S3Context | None,
) -> dict[str, Any]:
    if s3ctx is not None:
        return {
            "mode": "s3",
            "bucket": s3ctx.bucket,
            "prefix": s3ctx.prefix,
            "endpoint_url": s3ctx.endpoint_url,
        }
    return {
        "mode": "filesystem",
        "path": str(unsorted_root),
    }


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


def report_mapping(value: object) -> dict[str, Any]:
    """Return a dict payload for report helpers, falling back to an empty mapping."""
    return value if isinstance(value, dict) else {}


def report_text_field(
    source: object,
    key: str,
    *,
    default: str = "",
) -> str:
    """Read one report field as text with the module's existing fallback behavior."""
    return str(report_mapping(source).get(key) or default)


def report_int_field(
    source: object,
    key: str,
    *,
    default: int = 0,
) -> int:
    """Read one report field as an integer with the module's existing fallback behavior."""
    try:
        return int(report_mapping(source).get(key) or default)
    except Exception:
        return default


def format_report_range_line(
    *,
    start: object,
    end: object,
    block: str,
    count: int,
    single_range_prefix: str,
    multi_range_prefix: str,
    singular_unit: str,
    plural_unit: str,
    range_separator: str = "..",
    destination: str = "",
) -> str:
    """Format one chunk/sample range line while preserving singular/plural wording."""
    start_text = str(start)
    end_text = str(end)
    count_unit = singular_unit if count == 1 else plural_unit
    single_prefix = f"{single_range_prefix} " if single_range_prefix else ""
    multi_prefix = f"{multi_range_prefix} " if multi_range_prefix else ""
    if start_text == end_text:
        line = f"  - {single_prefix}{start_text} -> {block} ({count} {count_unit})"
    else:
        line = (
            f"  - {multi_prefix}{start_text}{range_separator}{end_text} -> {block} "
            f"({count} {count_unit})"
        )
    if destination:
        line += f" | {destination}"
    return line


def build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
    assignment_stats = set_record.get("assignment_stats")
    if not isinstance(assignment_stats, dict):
        return None

    direct_assignments = report_int_field(assignment_stats, "direct_assignments")
    inferred_assignments = report_int_field(assignment_stats, "inferred_assignments")
    unknown_assignments = report_int_field(assignment_stats, "unknown_assignments")
    return (
        "Assignment evidence: "
        f"{direct_assignments} direct, "
        f"{inferred_assignments} inferred, "
        f"{unknown_assignments} unknown"
    )


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    lines = ["Filename chunks:"]
    for chunk in set_record.get("filename_chunks", []):
        lines.append(
            format_report_range_line(
                start=report_text_field(chunk, "start"),
                end=report_text_field(chunk, "end"),
                block=report_text_field(chunk, "block", default="UNKNOWN"),
                count=report_int_field(chunk, "count"),
                single_range_prefix="",
                multi_range_prefix="",
                singular_unit="file",
                plural_unit="files",
                range_separator=" .. ",
                destination=report_text_field(chunk, "destination"),
            )
        )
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
        lines.append(
            format_report_range_line(
                start=report_int_field(point_range, "start"),
                end=report_int_field(point_range, "end"),
                block=report_text_field(point_range, "block", default="UNKNOWN"),
                count=report_int_field(point_range, "count"),
                single_range_prefix="sample",
                multi_range_prefix="samples",
                singular_unit="sample",
                plural_unit="samples",
            )
        )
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
