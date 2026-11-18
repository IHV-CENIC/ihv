"""Write sorted-set combination, split-lineage, and duplicate review artifacts."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Mapping

from ingestion.sorting.sorted_combination_lineage import (
    TRACKED_COMBINATION,
    combination_tracking_classification as _combination_tracking_classification,
)
from common.io.json_helpers import mapping_or_empty as _mapping, write_json
from common.values.text_values import markdown_report_cell as _markdown_cell
from common.values.text_values import report_text as _text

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
    """Project one metadata report into the flat set-relation review rows.

    Args:
        metadata_report: Sorted-media metadata report holding set validation.

    Returns:
        Rows ordered by relation type, set path, and marker file name.
    """

    validation = _mapping(metadata_report.get("set_validation"))
    rows: list[dict[str, str]] = []
    marker_identities: set[tuple[str, str]] = set()
    for record in _mappings(validation.get("sets")):
        extracted = _mapping(record.get("extracted_metadata"))
        for candidate in _mappings(extracted.get("combination_candidates")):
            rows.extend(_combination_rows(candidate, marker_identities))
        duplicate_row = _duplicate_row(record, extracted)
        if duplicate_row is not None:
            rows.append(duplicate_row)
    return sorted(
        rows,
        key=lambda row: (
            row["relation_type"],
            row["relative_set_path"],
            row["marker_file_name"],
        ),
    )


def _combination_rows(
    candidate: Mapping[str, Any],
    marker_identities: set[tuple[str, str]],
) -> Iterator[dict[str, str]]:
    """Yield one review row for each lineage marker this combination still needs.

    A marker is identified by its set path and file name. More than one candidate
    can plan the same marker, so `marker_identities` keeps the report to one row
    per marker and grows as rows are yielded.

    Args:
        candidate: One combination candidate from a set's extracted metadata.
        marker_identities: Marker identities already reported, updated in place.

    Yields:
        One row per newly reported lineage marker.
    """

    classification = _combination_tracking_classification(candidate)
    is_tracked = classification == TRACKED_COMBINATION
    related_paths = _sorted_paths(candidate.get("member_relative_set_paths"))
    for marker in _mappings(candidate.get("lineage_marker_plans")):
        identity = (_text(marker.get("relative_set_path")), _text(marker.get("file_name")))
        if not all(identity) or identity in marker_identities:
            continue
        marker_identities.add(identity)
        yield {
            "relative_set_path": identity[0],
            "relation_type": "combination",
            "classification": classification,
            "block_id": _text(candidate.get("block_id")),
            "related_set_paths": json.dumps(related_paths, separators=(",", ":")),
            "marker_file_name": identity[1],
            "marker_plan_json": json.dumps(marker, sort_keys=True),
            "review_action": "none" if is_tracked else "write_lineage_marker",
            "message": (
                "reciprocal combination lineage markers are present"
                if is_tracked
                else "time-adjacent set footprints jointly cover one block"
            ),
        }


def _duplicate_row(
    record: Mapping[str, Any],
    extracted: Mapping[str, Any],
) -> dict[str, str] | None:
    """Build one set's duplicate-tracking row.

    Args:
        record: One validated set record.
        extracted: That set's extracted metadata.

    Returns:
        The review row, or None when the set has no duplicate classification.
    """

    duplicate = _mapping(extracted.get("duplicate_tracking"))
    classification = _text(duplicate.get("classification"))
    if not classification:
        return None
    return {
        "relative_set_path": _text(record.get("relative_set_path")),
        "relation_type": "duplicate_tracking",
        "classification": classification,
        "block_id": _text(_mapping(record.get("path_metadata")).get("block_id")),
        "related_set_paths": json.dumps(
            _sorted_paths(duplicate.get("relative_set_paths")), separators=(",", ":")
        ),
        "marker_file_name": "",
        "marker_plan_json": "",
        "review_action": _duplicate_review_action(classification),
        "message": _duplicate_message(classification),
    }


def _mappings(value: Any) -> Iterator[Mapping[str, Any]]:
    """Yield each mapping in an optional report list, skipping other entries."""

    for item in value or []:
        if isinstance(item, Mapping):
            yield item


def _sorted_paths(value: Any) -> list[str]:
    """Return the non-empty report paths from an optional list, in sorted order."""

    return sorted(text for item in value or [] if (text := _text(item)))


def _duplicate_review_action(classification: str) -> str:
    """Return the review action one duplicate classification calls for."""

    if classification == "true_duplicate":
        return "review_true_duplicate"
    if classification.startswith("untracked_"):
        return "review_untracked_lineage"
    return "none"


def _duplicate_message(classification: str) -> str:
    """Explain one duplicate classification in reviewer-facing terms."""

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
    """Count each non-empty text value, keyed in sorted order."""

    counts: dict[str, int] = {}
    for value in values:
        text = _text(value)
        if text:
            counts[text] = counts.get(text, 0) + 1
    return dict(sorted(counts.items()))


def _write_markdown(path: Path, report: Mapping[str, Any]) -> None:
    """Write the review table, omitting the two JSON-payload columns.

    Args:
        path: Destination Markdown file, created with its parents.
        report: Relation report holding the row count and the rows.
    """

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
                _markdown_cell(row.get(column))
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


__all__ = [
    "SET_RELATION_COLUMNS",
    "build_sorted_media_set_relation_report",
    "write_sorted_media_set_relation_reports",
]
