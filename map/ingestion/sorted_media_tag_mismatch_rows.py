"""Row builders for sorted-media tag mismatch reports.

Sorted metadata reports contain nested set-validation findings, extracted metadata, spatial
assignment details, and optional split-candidate evidence. This module flattens that payload
into the stable row shape consumed by JSON, CSV, Markdown, and correction workflows.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan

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
        relative_set_path = text_value(set_record.get("relative_set_path"))
        findings = set_record.get("findings")
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if isinstance(finding, Mapping):
                rows.append(
                    _tag_mismatch_row(
                        set_record,
                        finding,
                        files_by_parent.get(relative_set_path, []),
                    )
                )
    return sorted(rows, key=lambda item: item["relative_set_path"])


def mapping_value(value: Any) -> Mapping[str, Any]:
    """Return ``value`` when it is a mapping, otherwise an empty mapping."""

    return value if isinstance(value, Mapping) else {}


def text_value(value: Any) -> str:
    """Return a stripped string representation suitable for report cells."""

    return str(value or "").strip()


def format_percent(value: Any) -> str:
    """Return a one-decimal percentage string for a numeric report value."""

    if value == "":
        return ""
    return f"{float(value):.1f}%"


def _tag_mismatch_row(
    set_record: Mapping[str, Any],
    finding: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    path_metadata = mapping_value(set_record.get("path_metadata"))
    extracted = mapping_value(set_record.get("extracted_metadata"))
    metadata_classification = mapping_value(extracted.get("classification"))
    spatial_assignment = mapping_value(extracted.get("spatial_assignment"))
    split_candidate = mapping_value(extracted.get("split_candidate"))
    block_counts = _block_counts(spatial_assignment.get("block_counts"))
    point_count = _positive_int(spatial_assignment.get("point_count")) or (
        sum(block_counts.values())
        + (_positive_int(spatial_assignment.get("unmatched_point_count")) or 0)
    )
    unmatched_count = _positive_int(spatial_assignment.get("unmatched_point_count")) or 0
    path_block = text_value(path_metadata.get("block_id"))
    gps_block = text_value(spatial_assignment.get("block_id"))
    suggested_block = text_value(spatial_assignment.get("suggested_block_id"))
    split_plan = build_split_candidate_plan(set_record, split_candidate, set_files)
    return {
        "relative_set_path": text_value(set_record.get("relative_set_path")),
        "path_block": path_block,
        "capture_date": text_value(
            path_metadata.get("capture_date") or extracted.get("capture_date")
        ),
        "source": text_value(path_metadata.get("source")),
        "set_name": text_value(path_metadata.get("set_name")),
        "asset_class": text_value(set_record.get("asset_class")),
        "modality": text_value(set_record.get("modality")),
        "classification_confidence": text_value(
            set_record.get("classification_confidence")
        ),
        "metadata_asset_class": text_value(metadata_classification.get("asset_class")),
        "metadata_modality": text_value(metadata_classification.get("modality")),
        "gps_block": gps_block,
        "gps_suggested_block": suggested_block,
        "gps_assignment_confidence": text_value(
            spatial_assignment.get("assignment_confidence")
        ),
        "gps_point_count": point_count or "",
        "gps_unmatched_point_count": unmatched_count if point_count else "",
        "gps_unmatched_percent": _percent(unmatched_count, point_count),
        "path_block_point_count": _count_for_block(block_counts, path_block),
        "path_block_percent": _percent_for_block(block_counts, path_block, point_count),
        "gps_block_point_count": _count_for_block(block_counts, gps_block),
        "gps_block_percent": _percent_for_block(block_counts, gps_block, point_count),
        "gps_suggested_block_point_count": _count_for_block(
            block_counts,
            suggested_block,
        ),
        "gps_suggested_block_percent": _percent_for_block(
            block_counts,
            suggested_block,
            point_count,
        ),
        "gps_block_percentages": _block_percentages(
            block_counts,
            point_count,
            unmatched_count,
        ),
        "split_candidate_blocks": _split_candidate_blocks(split_candidate),
        "split_candidate_section_count": (
            _positive_int(split_candidate.get("section_count")) or ""
        ),
        "split_candidate_overlap_percent": _ratio_percent(
            split_candidate.get("overlap_ratio")
        ),
        "split_candidate_sections": _split_candidate_sections(split_candidate),
        "split_candidate_plan_status": text_value(split_plan.get("status")),
        "split_candidate_plan_json": (
            json.dumps(split_plan, sort_keys=True) if split_plan else ""
        ),
        "review_action": _review_action(finding, split_plan),
        "finding_category": text_value(finding.get("category")),
        "priority": text_value(finding.get("priority")),
        "message": text_value(finding.get("message")),
    }


def _files_by_parent(value: Any) -> dict[str, list[Mapping[str, Any]]]:
    if not isinstance(value, list):
        return {}
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in value:
        if not isinstance(item, Mapping):
            continue
        parent = text_value(item.get("relative_parent"))
        if parent:
            grouped.setdefault(parent, []).append(item)
    return grouped


def _block_counts(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        return {}
    counts: dict[str, int] = {}
    for key, count in value.items():
        block = text_value(key)
        parsed = _positive_int(count)
        if block and parsed is not None:
            counts[block] = parsed
    return counts


def _split_candidate_blocks(split_candidate: Mapping[str, Any]) -> str:
    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, list):
        return ""
    return ", ".join(str(block) for block in blocks if str(block).strip())


def _split_candidate_sections(split_candidate: Mapping[str, Any]) -> str:
    sections = split_candidate.get("sections")
    if not isinstance(sections, list):
        return ""
    cells: list[str] = []
    for section in sections:
        if not isinstance(section, Mapping):
            continue
        block = text_value(section.get("block_id"))
        count = _positive_int(section.get("point_count"))
        percent = section.get("percent")
        if block and count is not None:
            cells.append(f"{block}: {count} pts ({percent}%)")
    return "; ".join(cells)


def _review_action(finding: Mapping[str, Any], split_plan: Mapping[str, Any]) -> str:
    category = text_value(finding.get("category"))
    if category == "split_candidate":
        return "split_block" if split_plan.get("status") == "ready" else "review_split_block"
    if category == "spatial_discrepancy":
        return "move_block"
    return "review"


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _count_for_block(block_counts: Mapping[str, int], block: str) -> int | str:
    return block_counts.get(block, "") if block else ""


def _percent_for_block(
    block_counts: Mapping[str, int],
    block: str,
    total: int | None,
) -> float | str:
    if not block:
        return ""
    return _percent(block_counts.get(block, 0), total)


def _percent(count: int, total: int | None) -> float | str:
    if not total:
        return ""
    return round((count / total) * 100, 1)


def _ratio_percent(value: Any) -> float | str:
    try:
        ratio = float(value)
    except (TypeError, ValueError):
        return ""
    return round(ratio * 100, 1)


def _block_percentages(
    block_counts: Mapping[str, int],
    point_count: int | None,
    unmatched_count: int,
) -> str:
    if not point_count:
        return ""
    segments = [
        f"{block}: {count}/{point_count} ({format_percent(_percent(count, point_count))})"
        for block, count in sorted(
            block_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]
    if unmatched_count:
        segments.append(
            "unmatched: "
            f"{unmatched_count}/{point_count} "
            f"({format_percent(_percent(unmatched_count, point_count))})"
        )
    return "; ".join(segments)


__all__ = [
    "TAG_MISMATCH_COLUMNS",
    "format_percent",
    "mapping_value",
    "sorted_tag_mismatch_rows",
    "text_value",
]
