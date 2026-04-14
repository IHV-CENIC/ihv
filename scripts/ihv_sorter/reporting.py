"""Plaintext and JSON report helpers for the unsorted-media sorter.

The helpers in this module format the human-readable text report, progress heartbeat payloads,
and structured JSON report emitted by the sorter.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ihv_sorter.field_extraction import as_dict, int_field, text_field
from ihv_sorter.models import S3Context, SorterOutputPaths


def current_report_date() -> str:
    """Return the current report date in the Pacific time zone.

    Returns:
        The current date formatted as ``YYYY-MM-DD``.
    """
    pacific = ZoneInfo("America/Los_Angeles")
    return dt.datetime.now(pacific).date().isoformat()


def disambiguate_output_path(output_path: Path) -> Path:
    """Pick a non-colliding output path by appending a numeric suffix.

    Args:
        output_path: Desired output path.

    Returns:
        The original path when unused, otherwise a numbered sibling path.
    """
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
    """Resolve the report, JSON, and progress output paths for a run.

    Args:
        args: Parsed CLI arguments.
        unsorted_root: Root directory for unsorted media.
        s3_mode: Whether the run is operating against S3-backed media.

    Returns:
        The resolved output path bundle.
    """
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
    """Build the source block for progress and JSON reports.

    Args:
        unsorted_root: Root directory for unsorted media.
        s3ctx: Optional S3 context for remote runs.

    Returns:
        A serializable mapping describing the source of the current run.
    """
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


def build_set_created_hint_line(
    label: str,
    value: str,
    *,
    file_name: str = "",
    source: str = "",
) -> str | None:
    """Build a single hint line for a resolved set-created value.

    Args:
        label: Label for the line.
        value: Resolved value to display.
        file_name: Optional source file name.
        source: Optional source label.

    Returns:
        A formatted hint line or ``None`` when ``value`` is empty.
    """
    if not value:
        return None

    parts = [value]
    if file_name:
        parts.append(f"from {file_name}")
    if source:
        parts.append(f"via {source}")
    return f"{label}: {' | '.join(parts)}"


def build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for the resolved set-created date.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines describing how the set-created date was resolved.
    """
    set_created_info = as_dict(set_record.get("set_created"))
    resolved_via = text_field(set_created_info, "resolved_via")
    if resolved_via:
        lines = [f"Set created: {set_record['set_date']} | via {resolved_via}"]
    else:
        lines = [f"Set created: {set_record['set_date']}"]

    metadata_line = build_set_created_hint_line(
        "Set created metadata",
        text_field(set_created_info, "metadata_date"),
        file_name=text_field(set_created_info, "metadata_file"),
        source=text_field(set_created_info, "metadata_source"),
    )
    if metadata_line is not None:
        lines.append(metadata_line)

    filename_line = build_set_created_hint_line(
        "Set created filename hint",
        text_field(set_created_info, "filename_date"),
        file_name=text_field(set_created_info, "filename_file"),
    )
    if filename_line is not None:
        lines.append(filename_line)

    last_modified_line = build_set_created_hint_line(
        "Set created last-modified hint",
        text_field(set_created_info, "last_modified_date"),
        file_name=text_field(set_created_info, "last_modified_file"),
        source=text_field(set_created_info, "last_modified_source"),
    )
    if last_modified_line is not None:
        lines.append(last_modified_line)

    discrepancy_note = text_field(set_created_info, "discrepancy_note")
    if discrepancy_note:
        lines.append(f"Date discrepancy: {discrepancy_note}")
    return lines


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
    """Format one range line while preserving singular and plural wording.

    Args:
        start: Range start value.
        end: Range end value.
        block: Block label for the range.
        count: Number of items in the range.
        single_range_prefix: Prefix when the range collapses to one value.
        multi_range_prefix: Prefix when the range spans multiple values.
        singular_unit: Unit label when count is one.
        plural_unit: Unit label when count is plural.
        range_separator: Text used between start and end when they differ.
        destination: Optional destination suffix.

    Returns:
        A formatted plaintext report line.
    """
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


def build_report_range_section_lines(
    title: str,
    ranges: list[dict[str, Any]] | None,
    *,
    start_value: Callable[[dict[str, Any]], object],
    end_value: Callable[[dict[str, Any]], object],
    single_range_prefix: str,
    multi_range_prefix: str,
    singular_unit: str,
    plural_unit: str,
    include_when_empty: bool = True,
    range_separator: str = "..",
    destination_value: Callable[[dict[str, Any]], str] | None = None,
) -> list[str]:
    """Build one report section from a sequence of contiguous range records.

    Args:
        title: Section heading for the report block.
        ranges: Structured range records to format.
        start_value: Callback that extracts the start value from one range record.
        end_value: Callback that extracts the end value from one range record.
        single_range_prefix: Prefix used when the range collapses to one value.
        multi_range_prefix: Prefix used when the range spans multiple values.
        singular_unit: Singular unit label for the count.
        plural_unit: Plural unit label for the count.
        include_when_empty: Whether to emit the section title when there are no ranges.
        range_separator: Text used between start and end when they differ.
        destination_value: Optional callback that extracts a destination suffix.

    Returns:
        Plaintext lines for the section, or an empty list when omitted.
    """
    section_ranges = ranges or []
    if not section_ranges and not include_when_empty:
        return []

    lines = [title]
    for raw_range in section_ranges:
        range_record = as_dict(raw_range)
        destination = ""
        if destination_value is not None:
            destination = destination_value(range_record)
        lines.append(
            format_report_range_line(
                start=start_value(range_record),
                end=end_value(range_record),
                block=text_field(range_record, "block", default="UNKNOWN"),
                count=int_field(range_record, "count"),
                single_range_prefix=single_range_prefix,
                multi_range_prefix=multi_range_prefix,
                singular_unit=singular_unit,
                plural_unit=plural_unit,
                range_separator=range_separator,
                destination=destination,
            )
        )
    return lines


def build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
    """Build the assignment-evidence summary line.

    Args:
        set_record: Structured set report payload.

    Returns:
        A summary line or ``None`` when no assignment stats exist.
    """
    assignment_stats = set_record.get("assignment_stats")
    if not isinstance(assignment_stats, dict):
        return None

    direct_assignments = int_field(assignment_stats, "direct_assignments")
    inferred_assignments = int_field(assignment_stats, "inferred_assignments")
    unknown_assignments = int_field(assignment_stats, "unknown_assignments")
    return (
        "Assignment evidence: "
        f"{direct_assignments} direct, "
        f"{inferred_assignments} inferred, "
        f"{unknown_assignments} unknown"
    )


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the filename-chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines for filename-derived chunks.
    """
    return build_report_range_section_lines(
        "Filename chunks:",
        set_record.get("filename_chunks"),
        start_value=lambda chunk: text_field(chunk, "start"),
        end_value=lambda chunk: text_field(chunk, "end"),
        single_range_prefix="",
        multi_range_prefix="",
        singular_unit="file",
        plural_unit="files",
        range_separator=" .. ",
        destination_value=lambda chunk: text_field(chunk, "destination"),
    )


def build_gps_seam_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the GPS seam summary line when a seam is detected.

    Args:
        set_record: Structured set report payload.

    Returns:
        A seam summary line or ``None`` when no seam was detected.
    """
    gps_seam_info = as_dict(set_record.get("gps_seam"))
    if not gps_seam_info.get("detected"):
        return None

    seam = as_dict(gps_seam_info.get("seam_transition"))
    before_block = text_field(seam, "before_block", default="UNKNOWN")
    after_block = text_field(seam, "after_block", default="UNKNOWN")
    before_end = text_field(seam, "before_end")
    after_start = text_field(seam, "after_start")
    line = f"GPS seam detected: {before_block} -> {after_block}"
    if before_end or after_start:
        line += f" between {before_end} and {after_start}"
    return line


def build_video_point_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the video-point chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines for video point chunks, or an empty list.
    """
    return build_report_range_section_lines(
        "Video point chunks:",
        set_record.get("video_point_chunks"),
        start_value=lambda point_range: int_field(point_range, "start"),
        end_value=lambda point_range: int_field(point_range, "end"),
        single_range_prefix="sample",
        multi_range_prefix="samples",
        singular_unit="sample",
        plural_unit="samples",
        include_when_empty=False,
    )


def build_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the plaintext report lines for a single set.

    Args:
        set_record: Structured set report payload.

    Returns:
        Complete plaintext lines for the set report.
    """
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
    """Append one set report to the plaintext report file.

    Args:
        report_path: Path to the plaintext report file.
        set_record: Structured set report payload.
    """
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
    """Append a change summary section to the plaintext report.

    Args:
        report_path: Path to the plaintext report file.
        changes: Inventory diff payload.
        previous_generated_at: Timestamp of the previous JSON report, if any.
        discrepancies: Human-readable discrepancy notes.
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
    }
    if source.get("mode") == "s3":
        payload["media_metadata"] = media_metadata
    return payload


def write_json_report(report_path: Path, payload: dict[str, Any]) -> None:
    """Write the JSON report payload to disk.

    Args:
        report_path: Path to the JSON report file.
        payload: JSON-serializable payload to write.
    """
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
