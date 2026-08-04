"""Write sorted-set combination, split-lineage, and duplicate review artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.sorted_combination_lineage import (
    TRACKED_COMBINATION,
    combination_tracking_classification as _combination_tracking_classification,
)
from map.ingestion.value_helpers import mapping_or_empty as _mapping
from map.ingestion.value_helpers import report_text as _text
from scripts.json_helpers import write_json

SET_RELATION_COLUMNS = [
    "relative_set_path",
    "relation_type",
    "classification",
    "block_id",
    "related_set_paths",
    "marker_file_name",
    "marker_plan_json",
    "review_action",
    "message",
]


def build_sorted_media_set_relation_report(
    metadata_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Return relation and duplicate rows separate from tag mismatches."""

    rows = _relation_rows(metadata_report)
    return {
        "schema_version": 1,
        "source": dict(_mapping(metadata_report.get("source"))),
        "row_count": len(rows),
        "by_relation_type": _counts(row["relation_type"] for row in rows),
        "by_classification": _counts(row["classification"] for row in rows),
        "rows": rows,
    }


def write_sorted_media_set_relation_reports(
    metadata_report: Mapping[str, Any],
    output_stem: str | Path,
) -> dict[str, Path]:
    """Write JSON, CSV, and Markdown relation artifacts."""

    stem = Path(output_stem)
    report = build_sorted_media_set_relation_report(metadata_report)
    paths = {
        "json": stem.with_suffix(".json"),
        "csv": stem.with_suffix(".csv"),
        "md": stem.with_suffix(".md"),
    }
    write_json(paths["json"], report, create_parents=True, sort_keys=True)
    paths["csv"].parent.mkdir(parents=True, exist_ok=True)
    with paths["csv"].open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SET_RELATION_COLUMNS)
        writer.writeheader()
        writer.writerows(report["rows"])
    _write_markdown(paths["md"], report)
    return paths


def _relation_rows(metadata_report: Mapping[str, Any]) -> list[dict[str, str]]:
    validation = _mapping(metadata_report.get("set_validation"))
    rows: list[dict[str, str]] = []
    marker_identities: set[tuple[str, str]] = set()
    for record in validation.get("sets") or []:
        if not isinstance(record, Mapping):
            continue
        relative_path = _text(record.get("relative_set_path"))
        extracted = _mapping(record.get("extracted_metadata"))
        for candidate in extracted.get("combination_candidates") or []:
            if not isinstance(candidate, Mapping):
                continue
            combination_classification = _combination_tracking_classification(candidate)
            combination_is_tracked = combination_classification == TRACKED_COMBINATION
            related_paths = sorted(
                _text(value)
                for value in candidate.get("member_relative_set_paths") or []
                if _text(value)
            )
            for marker in candidate.get("lineage_marker_plans") or []:
                if not isinstance(marker, Mapping):
                    continue
                marker_path = _text(marker.get("relative_set_path"))
                marker_name = _text(marker.get("file_name"))
                identity = (marker_path, marker_name)
                if not all(identity) or identity in marker_identities:
                    continue
                marker_identities.add(identity)
                rows.append(
                    {
                        "relative_set_path": marker_path,
                        "relation_type": "combination",
                        "classification": combination_classification,
                        "block_id": _text(candidate.get("block_id")),
                        "related_set_paths": json.dumps(related_paths, separators=(",", ":")),
                        "marker_file_name": marker_name,
                        "marker_plan_json": json.dumps(marker, sort_keys=True),
                        "review_action": (
                            "none" if combination_is_tracked else "write_lineage_marker"
                        ),
                        "message": (
                            "reciprocal combination lineage markers are present"
                            if combination_is_tracked
                            else "time-adjacent set footprints jointly cover one block"
                        ),
                    }
                )
        duplicate = _mapping(extracted.get("duplicate_tracking"))
        classification = _text(duplicate.get("classification"))
        if classification:
            related_paths = sorted(
                _text(value)
                for value in duplicate.get("relative_set_paths") or []
                if _text(value)
            )
            rows.append(
                {
                    "relative_set_path": relative_path,
                    "relation_type": "duplicate_tracking",
                    "classification": classification,
                    "block_id": _text(_mapping(record.get("path_metadata")).get("block_id")),
                    "related_set_paths": json.dumps(related_paths, separators=(",", ":")),
                    "marker_file_name": "",
                    "marker_plan_json": "",
                    "review_action": _duplicate_review_action(classification),
                    "message": _duplicate_message(classification),
                }
            )
    return sorted(
        rows,
        key=lambda row: (
            row["relation_type"],
            row["relative_set_path"],
            row["marker_file_name"],
        ),
    )


def _duplicate_review_action(classification: str) -> str:
    if classification == "true_duplicate":
        return "review_true_duplicate"
    if classification.startswith("untracked_"):
        return "review_untracked_lineage"
    return "none"


def _duplicate_message(classification: str) -> str:
    return {
        "true_duplicate": (
            "exact relative-path and byte-size inventories match across sorted paths"
        ),
        "untracked_duplicate_candidate": (
            "file name and size inventories match but complete ETag proof is unavailable"
        ),
        "untracked_legacy_split_candidate": (
            "capture identity repeats with different inventories and no lineage marker"
        ),
        "tracked_split": "split provenance marker distinguishes intentional child sets",
        "tracked_combination": "combination marker links time-adjacent partial sets",
    }.get(classification, "sorted-set relation requires review")


def _counts(values: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        text = _text(value)
        if text:
            counts[text] = counts.get(text, 0) + 1
    return dict(sorted(counts.items()))


def _write_markdown(path: Path, report: Mapping[str, Any]) -> None:
    lines = [
        "# Sorted Media Set Relations",
        "",
        f"Rows: {int(report.get('row_count') or 0)}",
        "",
        "| set | relation | classification | block | related sets | marker | action |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in report.get("rows") or []:
        if not isinstance(row, Mapping):
            continue
        lines.append(
            "| "
            + " | ".join(
                _markdown(row.get(column))
                for column in (
                    "relative_set_path",
                    "relation_type",
                    "classification",
                    "block_id",
                    "related_set_paths",
                    "marker_file_name",
                    "review_action",
                )
            )
            + " |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _markdown(value: Any) -> str:
    return _text(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


__all__ = [
    "SET_RELATION_COLUMNS",
    "build_sorted_media_set_relation_report",
    "write_sorted_media_set_relation_reports",
]
