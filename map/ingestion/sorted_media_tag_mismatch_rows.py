"""Row builders for sorted-media tag mismatch reports.

Sorted metadata reports contain nested set-validation findings, extracted metadata, spatial
assignment details, and optional split-candidate evidence. This module flattens that payload
into the stable row shape consumed by JSON, CSV, Markdown, and correction workflows.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from map.ingestion.sorted_media_tag_mismatch_values import (
    block_counts as _normalize_block_counts,
    block_percentages as _render_block_percentages,
    count_for_block as _count_block_points,
    percent as _calculate_percent,
    percent_for_block as _calculate_block_percent,
    ratio_percent as _calculate_ratio_percent,
    split_candidate_blocks as _split_candidate_blocks,
    split_candidate_sections as _split_candidate_sections,
)
from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan
from scripts.json_helpers import mapping_or_empty as _mapping_value
from scripts.numeric_values import nonnegative_int_or_none as _parse_positive_int
from scripts.text_values import report_text as _text_value

TAG_MISMATCH_COLUMNS = [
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


def sorted_tag_mismatch_rows(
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
    """Flatten one set-validation finding into the stable mismatch-row schema."""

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
    """Select the operator action implied by one finding and its split plan."""

    category = _text_value(finding.get("category"))
    if category == "split_candidate":
        return "split_block" if split_plan.get("status") == "ready" else "review_split_block"
    if category == "spatial_discrepancy":
        return "move_block"
    return "review"


__all__ = [
    "TAG_MISMATCH_COLUMNS",
    "sorted_tag_mismatch_rows",
]
