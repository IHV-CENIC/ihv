"""Build complete sorted-media mismatch reports and derivative artifacts.

Own private finding projection, CSV schema, paired Markdown labels and fields,
and ordered JSON, CSV and Markdown writes. Shared value formatting, split plans,
JSON transport and Markdown escaping retain independent contracts."""

from __future__ import annotations
import csv
from pathlib import Path
from typing import Any, Mapping
from ingestion.sorting.sorted_media_tag_mismatch_values import (
    format_percent as _format_percent,
    block_counts as _normalize_block_counts,
    block_percentages as _render_block_percentages,
    count_for_block as _count_block_points,
    percent as _calculate_percent,
    percent_for_block as _calculate_block_percent,
    ratio_percent as _calculate_ratio_percent,
    split_candidate_blocks as _split_candidate_blocks,
    split_candidate_sections as _split_candidate_sections,
)
from common.io.json_helpers import mapping_or_empty as _mapping_value, write_json
from common.values.text_values import (
    markdown_report_cell as _markdown_cell,
    report_text as _text_value,
)
import json
from ingestion.sorting.sorted_split_candidate_plan import build_split_candidate_plan
from common.values.numeric_values import nonnegative_int_or_none as _parse_positive_int


_MARKDOWN_COLUMNS = (
    ("relative_set_path", "relative_set_path"),
    ("path_block", "path_block"),
    ("path_block_pct", "path_block_percent"),
    ("gps_block", "gps_block"),
    ("gps_block_pct", "gps_block_percent"),
    ("gps_suggested_block", "gps_suggested_block"),
    ("gps_suggested_pct", "gps_suggested_block_percent"),
    ("gps_block_percentages", "gps_block_percentages"),
    ("split_blocks", "split_candidate_blocks"),
    ("split_sections", "split_candidate_sections"),
    ("split_plan", "split_candidate_plan_status"),
    ("review_action", "review_action"),
    ("asset_class", "asset_class"),
    ("finding_category", "finding_category"),
    ("priority", "priority"),
    ("message", "message"),
)


def build_sorted_media_tag_mismatch_report(
    metadata_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the complete mismatch report from nested sorted-set findings.

    Args:
        metadata_report: Sorted metadata report with source, summary, files, and findings.

    Returns:
        Source and summary counts plus stable set-path rows. Combination-only
        findings are excluded; split findings retain their safety-plan evidence.
    """

    summary = dict(metadata_report.get("summary") or {})
    set_summary = dict(summary.get("set_validation") or {})
    rows = _sorted_tag_mismatch_rows(metadata_report)
    return {
        "schema_version": 1,
        "source": dict(metadata_report.get("source") or {}),
        "flagged_count": len(rows),
        "ready_set_count": int(set_summary.get("ready_set_count") or 0),
        "review_needed_set_count": int(set_summary.get("review_needed_set_count") or 0),
        "rows": rows,
    }


def write_sorted_media_tag_mismatch_reports(
    metadata_report: Mapping[str, Any],
    output_stem: str | Path,
) -> dict[str, Path]:
    """Write JSON, CSV, then Markdown mismatch artifacts for one source report.

    Args:
        metadata_report: Sorted metadata report used for rows and source provenance.
        output_stem: Destination path whose suffix is replaced for each artifact.

    Returns:
        JSON, CSV, and Markdown paths after every write succeeds.

    Raises:
        OSError: If an artifact cannot be written. Earlier writes may remain.
    """

    stem = Path(output_stem)
    report = build_sorted_media_tag_mismatch_report(metadata_report)
    paths = {
        "json": stem.with_suffix(".json"),
        "csv": stem.with_suffix(".csv"),
        "md": stem.with_suffix(".md"),
    }
    write_json(paths["json"], report, create_parents=True, sort_keys=True)
    _write_tag_mismatch_csv(paths["csv"], report["rows"])
    _write_tag_mismatch_markdown(paths["md"], metadata_report, report)
    return paths


def _write_tag_mismatch_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write mismatch rows using the stable report column order.

    Args:
        path: Destination CSV path.
        rows: Flattened mismatch records to serialize.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_TAG_MISMATCH_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_tag_mismatch_markdown(
    path: Path,
    metadata_report: Mapping[str, Any],
    mismatch_report: Mapping[str, Any],
) -> None:
    """Write the operator-facing Markdown summary for mismatch rows.

    Args:
        path: Destination Markdown path.
        metadata_report: Source sorted metadata report used for provenance.
        mismatch_report: Flattened mismatch report containing summary counts and rows.
    """

    source = _mapping_value(metadata_report.get("source"))
    source_uri = _text_value(source.get("uri"))
    rows = mismatch_report.get("rows")
    if not isinstance(rows, list):
        rows = []
    lines = [
        "# Sorted Media Tag Mismatches",
        "",
        f"Source: `{source_uri}`",
        "",
        f"Flagged sets: {int(mismatch_report.get('flagged_count') or 0)}",
        "",
        f"Ready sets: {int(mismatch_report.get('ready_set_count') or 0)}",
        (f"Review-needed sets: {int(mismatch_report.get('review_needed_set_count') or 0)}"),
        "",
        "| " + " | ".join(label for label, _ in _MARKDOWN_COLUMNS) + " |",
        "| " + " | ".join("---" for _ in _MARKDOWN_COLUMNS) + " |",
    ]
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        lines.append(
            "| "
            + " | ".join(_markdown_row_cell(row, column) for _, column in _MARKDOWN_COLUMNS)
            + " |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _markdown_row_cell(row: Mapping[str, Any], column: str) -> str:
    """Render one mismatch row field using column-specific formatting.

    Args:
        row: Flattened mismatch record.
        column: Column name selected for the Markdown table.

    Returns:
        Escaped cell text, with percentages formatted to one decimal place.
    """

    value = row.get(column)
    if column.endswith("_percent"):
        value = _format_percent(value)
    return _markdown_cell(value)


_TAG_MISMATCH_COLUMNS = [
    "relative_set_path",
    "path_block",
    "capture_date",
    "source",
    "set_name",
    "asset_class",
    "modality",
    "classification_confidence",
    "metadata_asset_class",
    "metadata_modality",
    "gps_block",
    "gps_suggested_block",
    "gps_assignment_confidence",
    "gps_point_count",
    "gps_unmatched_point_count",
    "gps_unmatched_percent",
    "path_block_point_count",
    "path_block_percent",
    "gps_block_point_count",
    "gps_block_percent",
    "gps_suggested_block_point_count",
    "gps_suggested_block_percent",
    "gps_block_percentages",
    "split_candidate_blocks",
    "split_candidate_section_count",
    "split_candidate_overlap_percent",
    "split_candidate_sections",
    "split_candidate_plan_status",
    "split_candidate_plan_json",
    "review_action",
    "finding_category",
    "priority",
    "message",
]


_NON_MISMATCH_FINDING_CATEGORIES = frozenset({"combination_candidate"})


def _sorted_tag_mismatch_rows(
    metadata_report: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return flattened sorted-media mismatch rows in stable set-path order.

    Args:
        metadata_report: Full sorted-media metadata report containing ``set_validation`` and
            optional file records.

    Returns:
        Flattened rows for set-validation findings. Reports without usable validation payloads
        return an empty list.
    """

    set_validation = metadata_report.get("set_validation")
    if not isinstance(set_validation, Mapping):
        return []
    rows: list[dict[str, Any]] = []
    files_by_parent = _files_by_parent(metadata_report.get("files"))
    for set_record in set_validation.get("sets", []):
        if not isinstance(set_record, Mapping):
            continue
        relative_set_path = _text_value(set_record.get("relative_set_path"))
        findings = set_record.get("findings")
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if (
                isinstance(finding, Mapping)
                and _text_value(finding.get("category"))
                not in _NON_MISMATCH_FINDING_CATEGORIES
            ):
                rows.append(
                    _tag_mismatch_row(
                        set_record,
                        finding,
                        files_by_parent.get(relative_set_path, []),
                    )
                )
    return sorted(rows, key=lambda item: item["relative_set_path"])


def _tag_mismatch_row(
    set_record: Mapping[str, Any],
    finding: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Project one finding and its set evidence into an artifact row.

    Args:
        set_record: Sorted path, classification, and extracted spatial evidence.
        finding: Individual validation result with category, priority, and message.
        set_files: File records supplied to split planning for this set.

    Returns:
        A row with path and GPS counts, percentage fallbacks, split details,
        the serialized split plan when present, and the selected review action.
    """

    path_metadata = _mapping_value(set_record.get("path_metadata"))
    extracted = _mapping_value(set_record.get("extracted_metadata"))
    metadata_classification = _mapping_value(extracted.get("classification"))
    spatial_assignment = _mapping_value(extracted.get("spatial_assignment"))
    split_candidate = _mapping_value(extracted.get("split_candidate"))
    block_counts = _normalize_block_counts(spatial_assignment.get("block_counts"))
    point_count = _parse_positive_int(spatial_assignment.get("point_count")) or (
        sum(block_counts.values())
        + (_parse_positive_int(spatial_assignment.get("unmatched_point_count")) or 0)
    )
    unmatched_count = _parse_positive_int(spatial_assignment.get("unmatched_point_count")) or 0
    path_block = _text_value(path_metadata.get("block_id"))
    gps_block = _text_value(spatial_assignment.get("block_id"))
    suggested_block = _text_value(spatial_assignment.get("suggested_block_id"))
    split_plan = build_split_candidate_plan(set_record, split_candidate, set_files)
    return {
        "relative_set_path": _text_value(set_record.get("relative_set_path")),
        "path_block": path_block,
        "capture_date": _text_value(
            path_metadata.get("capture_date") or extracted.get("capture_date")
        ),
        "source": _text_value(path_metadata.get("source")),
        "set_name": _text_value(path_metadata.get("set_name")),
        "asset_class": _text_value(set_record.get("asset_class")),
        "modality": _text_value(set_record.get("modality")),
        "classification_confidence": _text_value(set_record.get("classification_confidence")),
        "metadata_asset_class": _text_value(metadata_classification.get("asset_class")),
        "metadata_modality": _text_value(metadata_classification.get("modality")),
        "gps_block": gps_block,
        "gps_suggested_block": suggested_block,
        "gps_assignment_confidence": _text_value(
            spatial_assignment.get("assignment_confidence")
        ),
        "gps_point_count": point_count or "",
        "gps_unmatched_point_count": unmatched_count if point_count else "",
        "gps_unmatched_percent": _calculate_percent(unmatched_count, point_count),
        "path_block_point_count": _count_block_points(block_counts, path_block),
        "path_block_percent": _calculate_block_percent(block_counts, path_block, point_count),
        "gps_block_point_count": _count_block_points(block_counts, gps_block),
        "gps_block_percent": _calculate_block_percent(block_counts, gps_block, point_count),
        "gps_suggested_block_point_count": _count_block_points(
            block_counts,
            suggested_block,
        ),
        "gps_suggested_block_percent": _calculate_block_percent(
            block_counts,
            suggested_block,
            point_count,
        ),
        "gps_block_percentages": _render_block_percentages(
            block_counts,
            point_count,
            unmatched_count,
        ),
        "split_candidate_blocks": _split_candidate_blocks(split_candidate),
        "split_candidate_section_count": (
            _parse_positive_int(split_candidate.get("section_count")) or ""
        ),
        "split_candidate_overlap_percent": _calculate_ratio_percent(
            split_candidate.get("overlap_ratio")
        ),
        "split_candidate_sections": _split_candidate_sections(split_candidate),
        "split_candidate_plan_status": _text_value(split_plan.get("status")),
        "split_candidate_plan_json": (
            json.dumps(split_plan, sort_keys=True) if split_plan else ""
        ),
        "review_action": _review_action(finding, split_plan),
        "finding_category": _text_value(finding.get("category")),
        "priority": _text_value(finding.get("priority")),
        "message": _text_value(finding.get("message")),
    }


def _files_by_parent(value: Any) -> dict[str, list[Mapping[str, Any]]]:
    """Group file records by their normalized relative parent path."""

    if not isinstance(value, list):
        return {}
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in value:
        if not isinstance(item, Mapping):
            continue
        parent = _text_value(item.get("relative_parent"))
        if parent:
            grouped.setdefault(parent, []).append(item)
    return grouped


def _review_action(finding: Mapping[str, Any], split_plan: Mapping[str, Any]) -> str:
    """Select the operator action implied by a finding and its split plan.

    Args:
        finding: Validation result whose category determines the action family.
        split_plan: Split readiness evidence used only for split findings.

    Returns:
        Ready split, split review, block move, or generic review action token.
    """

    category = _text_value(finding.get("category"))
    if category == "split_candidate":
        return "split_block" if split_plan.get("status") == "ready" else "review_split_block"
    if category == "spatial_discrepancy":
        return "move_block"
    return "review"


__all__ = ["build_sorted_media_tag_mismatch_report", "write_sorted_media_tag_mismatch_reports"]
