"""Derivative mismatch artifacts for sorted-media metadata reports."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping

from scripts.json_helpers import write_json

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


def build_sorted_media_tag_mismatch_report(
    metadata_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Return flattened mismatch rows from a sorted-media metadata report."""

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
    """Write JSON, CSV, and Markdown mismatch artifacts beside the metadata report."""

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


def _sorted_tag_mismatch_rows(
    metadata_report: Mapping[str, Any],
) -> list[dict[str, Any]]:
    set_validation = metadata_report.get("set_validation")
    if not isinstance(set_validation, Mapping):
        return []
    rows: list[dict[str, Any]] = []
    files_by_parent = _files_by_parent(metadata_report.get("files"))
    for set_record in set_validation.get("sets", []):
        if not isinstance(set_record, Mapping):
            continue
        relative_set_path = _text(set_record.get("relative_set_path"))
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


def _tag_mismatch_row(
    set_record: Mapping[str, Any],
    finding: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    path_metadata = _mapping(set_record.get("path_metadata"))
    extracted = _mapping(set_record.get("extracted_metadata"))
    metadata_classification = _mapping(extracted.get("classification"))
    spatial_assignment = _mapping(extracted.get("spatial_assignment"))
    split_candidate = _mapping(extracted.get("split_candidate"))
    block_counts = _block_counts(spatial_assignment.get("block_counts"))
    point_count = _positive_int(spatial_assignment.get("point_count")) or (
        sum(block_counts.values())
        + (_positive_int(spatial_assignment.get("unmatched_point_count")) or 0)
    )
    unmatched_count = _positive_int(spatial_assignment.get("unmatched_point_count")) or 0
    path_block = _text(path_metadata.get("block_id"))
    gps_block = _text(spatial_assignment.get("block_id"))
    suggested_block = _text(spatial_assignment.get("suggested_block_id"))
    split_plan = _split_candidate_plan(set_record, split_candidate, set_files)
    return {
        "relative_set_path": _text(set_record.get("relative_set_path")),
        "path_block": path_block,
        "capture_date": _text(
            path_metadata.get("capture_date") or extracted.get("capture_date")
        ),
        "source": _text(path_metadata.get("source")),
        "set_name": _text(path_metadata.get("set_name")),
        "asset_class": _text(set_record.get("asset_class")),
        "modality": _text(set_record.get("modality")),
        "classification_confidence": _text(
            set_record.get("classification_confidence")
        ),
        "metadata_asset_class": _text(metadata_classification.get("asset_class")),
        "metadata_modality": _text(metadata_classification.get("modality")),
        "gps_block": gps_block,
        "gps_suggested_block": suggested_block,
        "gps_assignment_confidence": _text(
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
        "split_candidate_plan_status": _text(split_plan.get("status")),
        "split_candidate_plan_json": (
            json.dumps(split_plan, sort_keys=True) if split_plan else ""
        ),
        "review_action": _review_action(finding, split_plan),
        "finding_category": _text(finding.get("category")),
        "priority": _text(finding.get("priority")),
        "message": _text(finding.get("message")),
    }


def _write_tag_mismatch_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TAG_MISMATCH_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_tag_mismatch_markdown(
    path: Path,
    metadata_report: Mapping[str, Any],
    mismatch_report: Mapping[str, Any],
) -> None:
    source = _mapping(metadata_report.get("source"))
    source_uri = _text(source.get("uri"))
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
        (
            "Review-needed sets: "
            f"{int(mismatch_report.get('review_needed_set_count') or 0)}"
        ),
        "",
        (
            "| relative_set_path | path_block | path_block_pct | gps_block | "
            "gps_block_pct | gps_suggested_block | gps_suggested_pct | "
            "gps_block_percentages | split_blocks | split_sections | "
            "split_plan | review_action | asset_class | finding_category | "
            "priority | message |"
        ),
        (
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
            "--- | --- | --- | --- |"
        ),
    ]
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        columns = [
            "relative_set_path",
            "path_block",
            "path_block_percent",
            "gps_block",
            "gps_block_percent",
            "gps_suggested_block",
            "gps_suggested_block_percent",
            "gps_block_percentages",
            "split_candidate_blocks",
            "split_candidate_sections",
            "split_candidate_plan_status",
            "review_action",
            "asset_class",
            "finding_category",
            "priority",
            "message",
        ]
        lines.append(
            "| "
            + " | ".join(
                _markdown_row_cell(row, column)
                for column in columns
            )
            + " |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _files_by_parent(value: Any) -> dict[str, list[Mapping[str, Any]]]:
    if not isinstance(value, list):
        return {}
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in value:
        if not isinstance(item, Mapping):
            continue
        parent = _text(item.get("relative_parent"))
        if parent:
            grouped.setdefault(parent, []).append(item)
    return grouped


def _block_counts(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        return {}
    counts: dict[str, int] = {}
    for key, count in value.items():
        block = _text(key)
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
        block = _text(section.get("block_id"))
        count = _positive_int(section.get("point_count"))
        percent = section.get("percent")
        if block and count is not None:
            cells.append(f"{block}: {count} pts ({percent}%)")
    return "; ".join(cells)


def _split_candidate_plan(
    set_record: Mapping[str, Any],
    split_candidate: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    if not split_candidate.get("candidate"):
        return {}
    relative_set_path = _text(set_record.get("relative_set_path"))
    blocks = _split_blocks(split_candidate)
    if not relative_set_path or not blocks:
        return {"action": "split_block", "status": "missing_split_metadata"}
    media_paths = _paths_for_role(set_files, "media")
    sidecar_paths = _paths_for_role(set_files, "sidecar")
    media_by_path = {path: item for path, item in _files_by_relative_path(set_files).items()}
    key_to_relative = {
        _text(item.get("key")): _text(item.get("relative_path"))
        for item in set_files
        if _text(item.get("key")) and _text(item.get("relative_path"))
    }
    media_groups = _ordered_media_groups(set_files)
    assigned_by_block: dict[str, set[str]] = {block: set() for block in blocks}
    for section in _split_sections(split_candidate):
        block = _text(section.get("block_id"))
        if block not in assigned_by_block:
            continue
        section_media = _section_media_paths(
            section,
            media_by_path=media_by_path,
            key_to_relative=key_to_relative,
        )
        section_media.update(_media_paths_for_section_indexes(section, media_groups))
        assigned_by_block[block].update(section_media)
    assigned_paths = set().union(*assigned_by_block.values()) if assigned_by_block else set()
    shared_media = sorted(path for path in media_paths if path not in assigned_paths)
    for block in blocks:
        assigned_by_block[block].update(shared_media)
    status = "ready" if media_paths else "no_media_files"
    return {
        "action": "split_block",
        "blocks": [
            {
                "block_id": block,
                "media_relative_paths": sorted(assigned_by_block[block]),
                "sidecar_relative_paths": sidecar_paths,
            }
            for block in blocks
        ],
        "relative_set_path": relative_set_path,
        "shared_media_relative_paths": shared_media,
        "status": status,
    }


def _review_action(finding: Mapping[str, Any], split_plan: Mapping[str, Any]) -> str:
    category = _text(finding.get("category"))
    if category == "split_candidate":
        return "split_block" if split_plan.get("status") == "ready" else "review_split_block"
    if category == "spatial_discrepancy":
        return "move_block"
    return "review"


def _split_blocks(split_candidate: Mapping[str, Any]) -> list[str]:
    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, list):
        return []
    return sorted({_text(block) for block in blocks if _text(block)})


def _split_sections(split_candidate: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    sections = split_candidate.get("sections")
    if not isinstance(sections, list):
        return []
    return [section for section in sections if isinstance(section, Mapping)]


def _paths_for_role(files: list[Mapping[str, Any]], role: str) -> list[str]:
    return sorted(
        {
            _text(item.get("relative_path"))
            for item in files
            if _text(item.get("role")) == role and _text(item.get("relative_path"))
        }
    )


def _files_by_relative_path(
    files: list[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    return {
        _text(item.get("relative_path")): item
        for item in files
        if _text(item.get("relative_path"))
    }


def _section_media_paths(
    section: Mapping[str, Any],
    *,
    media_by_path: Mapping[str, Mapping[str, Any]],
    key_to_relative: Mapping[str, str],
) -> set[str]:
    paths: set[str] = set()
    relative_paths = section.get("relative_paths")
    if not isinstance(relative_paths, list):
        return paths
    for value in relative_paths:
        relative_path = _text(value)
        if not relative_path:
            continue
        item = media_by_path.get(relative_path)
        if item is not None and _text(item.get("role")) == "media":
            paths.add(relative_path)
            continue
        sidecar = media_by_path.get(relative_path)
        if sidecar is None:
            sidecar = {}
        paired_keys = sidecar.get("paired_media_keys")
        if isinstance(paired_keys, list):
            paths.update(
                key_to_relative.get(_text(key), "")
                for key in paired_keys
                if key_to_relative.get(_text(key), "")
            )
    return paths


def _media_paths_for_section_indexes(
    section: Mapping[str, Any],
    media_groups: list[list[str]],
) -> set[str]:
    start = _positive_int(section.get("start_index"))
    end = _positive_int(section.get("end_index"))
    if start is None or end is None or end < start:
        return set()
    paths: set[str] = set()
    for group in media_groups[start : end + 1]:
        paths.update(group)
    return paths


def _ordered_media_groups(files: list[Mapping[str, Any]]) -> list[list[str]]:
    grouped: dict[tuple[str, str], list[str]] = {}
    group_order: dict[tuple[str, str], tuple[str, str, int, str]] = {}
    for item in files:
        if _text(item.get("role")) != "media":
            continue
        relative_path = _text(item.get("relative_path"))
        if not relative_path:
            continue
        filename_metadata = _mapping(item.get("filename_metadata"))
        point_index = _positive_int(filename_metadata.get("point_index"))
        if point_index and point_index > 0:
            group_key = ("point", str(point_index))
        else:
            group_key = ("path", relative_path)
        grouped.setdefault(group_key, []).append(relative_path)
        group_order.setdefault(group_key, _file_order_key(item))
    return [
        sorted(grouped[key])
        for key, _order in sorted(group_order.items(), key=lambda item: item[1])
    ]


def _file_order_key(item: Mapping[str, Any]) -> tuple[str, str, int, str]:
    filename_metadata = _mapping(item.get("filename_metadata"))
    point_index = _positive_int(filename_metadata.get("point_index"))
    return (
        _text(filename_metadata.get("date_token")),
        _text(filename_metadata.get("time_token")),
        point_index or 0,
        _text(item.get("relative_path") or item.get("key")),
    )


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
        f"{block}: {count}/{point_count} ({_format_percent(_percent(count, point_count))})"
        for block, count in sorted(
            block_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]
    if unmatched_count:
        segments.append(
            "unmatched: "
            f"{unmatched_count}/{point_count} "
            f"({_format_percent(_percent(unmatched_count, point_count))})"
        )
    return "; ".join(segments)


def _format_percent(value: Any) -> str:
    if value == "":
        return ""
    return f"{float(value):.1f}%"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _markdown_cell(value: Any) -> str:
    return _text(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _markdown_row_cell(row: Mapping[str, Any], column: str) -> str:
    value = row.get(column)
    if column.endswith("_percent"):
        value = _format_percent(value)
    return _markdown_cell(value)


__all__ = [
    "TAG_MISMATCH_COLUMNS",
    "build_sorted_media_tag_mismatch_report",
    "write_sorted_media_tag_mismatch_reports",
]
