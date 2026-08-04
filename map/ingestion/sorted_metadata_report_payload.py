"""Merge and envelope helpers for sorted-media metadata reports."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from map.ingestion.extractor_execution import extractor_output_summary
from map.ingestion.sorted_combination_lineage import (
    annotate_sorted_combination_lineage as _annotate_sorted_combination_lineage,
)
from map.ingestion.sorted_single_block_source_grouping import (
    group_sorted_single_block_source_sets as _group_sorted_single_block_source_sets,
    replace_grouped_file_parents as _replace_grouped_file_parents,
)
from map.ingestion.spatial_set_relations import (
    annotate_spatial_set_relations as _annotate_spatial_set_relations,
    relation_findings as _relation_findings,
)
from map.ingestion.sorted_set_duplicate_lineage import (
    annotate_sorted_set_duplicates as _annotate_sorted_set_duplicates,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import (
    mapping_or_empty as _mapping,
    report_text as _text,
)


def merge_sorted_metadata_report_payloads(
    reports: Iterable[Mapping[str, Any]],
    *,
    bucket: str,
    sorted_prefix: str,
    uri: str,
) -> dict[str, Any]:
    """Merge per-set sorted metadata reports into the standard report envelope."""

    files = _unique_records_by_string_key(
        (
            dict(file_record)
            for report in reports
            for file_record in report.get("files", [])
            if isinstance(file_record, Mapping)
        ),
        "key",
    )
    set_records = _unique_records_by_string_key(
        (
            dict(set_record)
            for report in reports
            for set_record in dict(report.get("set_validation") or {}).get("sets", [])
            if isinstance(set_record, Mapping)
        ),
        "relative_set_path",
    )
    set_records = _annotate_spatial_set_relations(set_records)
    set_records = _annotate_sorted_combination_lineage(set_records, files)
    set_records = _with_relation_findings(set_records)
    set_records, grouped_paths = _group_sorted_single_block_source_sets(set_records)
    files = _replace_grouped_file_parents(files, grouped_paths)
    set_records = _suppress_split_findings_for_sorted_siblings(set_records)
    set_records = _annotate_sorted_set_duplicates(set_records, files)
    set_validation = _merged_set_validation(set_records)
    return metadata_report_payload(
        bucket,
        sorted_prefix,
        uri,
        files,
        set_validation,
    )


def _with_relation_findings(
    set_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Add combination/mixed findings after cross-partial relation analysis."""

    updated: list[dict[str, Any]] = []
    for item in set_records:
        record = dict(item)
        findings = [
            dict(finding)
            for finding in record.get("findings") or []
            if isinstance(finding, Mapping)
        ]
        existing = {
            (str(finding.get("category") or ""), str(finding.get("message") or ""))
            for finding in findings
        }
        for finding in _relation_findings(record):
            identity = (finding["category"], finding["message"])
            if identity not in existing:
                findings.append(finding)
                existing.add(identity)
        record["findings"] = findings
        record["status"] = "needs_review" if findings else "ready"
        updated.append(record)
    return updated


def metadata_report_payload(
    bucket: str,
    sorted_prefix: str,
    uri: str,
    files: Sequence[dict[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the standard sorted metadata report envelope."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": uri,
        },
        "summary": sorted_metadata_summary(files, set_validation),
        "set_validation": set_validation,
        "files": files,
    }


def sorted_metadata_summary(
    files: Sequence[Mapping[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate high-level counts across per-file sorted metadata records."""

    sidecar_link_count = sum(len(item.get("sidecar_keys", [])) for item in files)
    return {
        "file_count": len(files),
        "total_size": sum(int(item["size"]) for item in files),
        "by_role": sorted_string_counts(item["role"] for item in files),
        "by_extension": sorted_string_counts(item["extension"] for item in files),
        "by_media_kind": sorted_string_counts(item["media_kind"] for item in files),
        "media_sidecar_link_count": sidecar_link_count,
        "extractor_outputs": extractor_output_summary(files),
        "set_validation": {
            "set_count": int(set_validation.get("set_count", 0)),
            "ready_set_count": int(set_validation.get("ready_set_count", 0)),
            "review_needed_set_count": int(set_validation.get("review_needed_set_count", 0)),
            "by_finding_category": dict(set_validation.get("by_finding_category") or {}),
            "by_priority": dict(set_validation.get("by_priority") or {}),
        },
    }


def _unique_records_by_string_key(
    records: Iterable[Mapping[str, Any]],
    key_name: str,
) -> list[dict[str, Any]]:
    """Return records de-duplicated by a stable string key."""

    by_key: dict[str, dict[str, Any]] = {}
    missing_key: list[dict[str, Any]] = []
    for record in records:
        item = dict(record)
        key = str(item.get(key_name) or "")
        if not key:
            missing_key.append(item)
            continue
        by_key.setdefault(key, item)
    return (
        sorted(by_key.values(), key=lambda item: str(item.get(key_name) or "")) + missing_key
    )


def _merged_set_validation(
    set_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-set validation records from partial reports."""

    review_sets = [item for item in set_records if item.get("status") == "needs_review"]
    categories = [
        str(finding["category"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("category")
    ]
    priorities = [
        str(finding["priority"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("priority")
    ]
    return {
        "set_count": len(set_records),
        "ready_set_count": len(set_records) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(categories),
        "by_priority": sorted_string_counts(priorities),
        "sets": [dict(item) for item in set_records],
    }


def _suppress_split_findings_for_sorted_siblings(
    set_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Drop split findings when sibling sorted sets already cover those blocks."""

    sibling_blocks_by_key: dict[tuple[str, str, str], set[str]] = {}
    for item in set_records:
        path_metadata = _mapping(item.get("path_metadata"))
        sibling_key = _sibling_key(path_metadata)
        path_block = _text(path_metadata.get("block_id"))
        if sibling_key is None or not path_block:
            continue
        sibling_blocks_by_key.setdefault(sibling_key, set()).add(path_block)

    suppressed: list[dict[str, Any]] = []
    for item in set_records:
        record = dict(item)
        findings = [
            dict(finding)
            for finding in record.get("findings", [])
            if isinstance(finding, Mapping)
        ]
        split_blocks = _split_candidate_blocks(record)
        path_metadata = _mapping(record.get("path_metadata"))
        sibling_key = _sibling_key(path_metadata)
        path_block = _text(path_metadata.get("block_id"))
        sibling_blocks = (
            sibling_blocks_by_key.get(sibling_key, set()) if sibling_key else set()
        )
        if (
            path_block
            and len(sibling_blocks) > 1
            and path_block in split_blocks
            and split_blocks.issubset(sibling_blocks)
        ):
            findings = [
                finding
                for finding in findings
                if str(finding.get("category") or "") != "split_candidate"
            ]
        record["findings"] = findings
        record["status"] = "needs_review" if findings else "ready"
        suppressed.append(record)
    return suppressed


def _sibling_key(path_metadata: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """Return the capture identity used to compare already-sorted sibling sets.

    Args:
        path_metadata: Sorted-path metadata containing capture date, source, and set name.

    Returns:
        A complete sibling identity, or ``None`` when any identity field is blank.
    """

    capture_date = _text(path_metadata.get("capture_date"))
    source = _text(path_metadata.get("source"))
    set_name = _text(path_metadata.get("set_name"))
    if not capture_date or not source or not set_name:
        return None
    return (capture_date, source, set_name)


def _split_candidate_blocks(set_record: Mapping[str, Any]) -> set[str]:
    """Return normalized destination blocks from one active split candidate.

    Args:
        set_record: Sorted validation record with optional extracted split evidence.

    Returns:
        The nonblank candidate block IDs, or an empty set for inactive or malformed evidence.
    """

    extracted = _mapping(set_record.get("extracted_metadata"))
    split_candidate = _mapping(extracted.get("split_candidate"))
    if not split_candidate.get("candidate"):
        return set()
    if split_candidate.get("mixed_combination_split"):
        return set()
    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, Sequence) or isinstance(blocks, str):
        return set()
    return {_text(block) for block in blocks if _text(block)}


__all__ = [
    "merge_sorted_metadata_report_payloads",
    "metadata_report_payload",
    "sorted_metadata_summary",
]
