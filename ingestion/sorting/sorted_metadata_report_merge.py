"""Merge and reconcile partial sorted-media metadata reports.

This owner deduplicates per-set extraction results, applies cross-set spatial and lineage
policy, groups compatible source sets, suppresses findings covered by sorted siblings,
and owns the final envelope and private summaries.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from itertools import tee

from ingestion.sorting.sorted_set_validation_findings import (
    build_sorted_relation_findings as _build_sorted_relation_findings,
)
from ingestion.sorting.set_quality_flags import (
    annotate_set_quality_flags as _annotate_set_quality_flags,
    quality_fields_for_set as _quality_fields_for_set,
)
from ingestion.sorting.sorted_combination_lineage import (
    annotate_sorted_combination_lineage as _annotate_sorted_combination_lineage,
)
from ingestion.media.extractor_output_summary import extractor_output_summary
from ingestion.sorting.sorted_set_duplicate_lineage import (
    annotate_sorted_set_duplicates as _annotate_sorted_set_duplicates,
)
from ingestion.sorting.single_block_source_grouping import (
    group_sorted_single_block_source_sets as _group_sorted_single_block_source_sets,
    replace_grouped_file_parents as _replace_grouped_file_parents,
)
from ingestion.spatial.spatial_set_relations import (
    annotate_spatial_set_relations as _annotate_spatial_set_relations,
)
from common.io.json_helpers import mapping_or_empty as _mapping
from common.values.summary_values import sorted_string_counts
from common.values.text_values import report_text as _text


def merge_sorted_metadata_report_payloads(
    reports: Iterable[Mapping[str, Any]],
    *,
    bucket: str,
    sorted_prefix: str,
    uri: str,
) -> dict[str, Any]:
    """Reconcile partial reports and return the standard sorted report payload.

    Args:
        reports: Per-set report payloads in any order, including one-shot iterables.
        bucket: S3 bucket containing the sorted media.
        sorted_prefix: Canonical sorted-media object prefix.
        uri: Complete source URI recorded in the final report.

    Returns:
        Deduplicated, relation-annotated, grouped, and summarized report payload.
    """

    file_reports, validation_reports = tee(reports)
    files = _unique_records_by_string_key(
        (
            dict(file_record)
            for report in file_reports
            for file_record in report.get("files", [])
            if isinstance(file_record, Mapping)
        ),
        "key",
    )
    set_records = _unique_records_by_string_key(
        (
            dict(set_record)
            for report in validation_reports
            for set_record in dict(report.get("set_validation") or {}).get("sets", [])
            if isinstance(set_record, Mapping)
        ),
        "relative_set_path",
    )
    set_records = _annotate_relations_with_capture_files(set_records, files)
    set_records = _annotate_set_quality_flags(set_records)
    set_records = _annotate_sorted_combination_lineage(set_records, files)
    set_records = _with_relation_findings(set_records)
    set_records = _annotate_sorted_set_duplicates(set_records, files)
    set_records, grouped_paths = _group_sorted_single_block_source_sets(set_records)
    files = _replace_grouped_file_parents(files, grouped_paths)
    set_records = _refresh_quality_flags_with_files(set_records, files)
    set_records = _suppress_split_findings_for_sorted_siblings(set_records)
    set_validation = _merged_set_validation(set_records)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": uri,
        },
        "summary": _sorted_metadata_summary(files, set_validation),
        "set_validation": set_validation,
        "files": files,
    }


def _refresh_quality_flags_with_files(
    set_records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Recompute quality after source/day/block grouping changes set membership."""

    files_by_parent: dict[str, list[Mapping[str, Any]]] = {}
    for file_record in files:
        parent = str(file_record.get("relative_parent") or "")
        if parent:
            files_by_parent.setdefault(parent, []).append(file_record)

    refreshed: list[dict[str, Any]] = []
    for item in set_records:
        record = dict(item)
        parent = str(record.get("relative_set_path") or "")
        record.update(_quality_fields_for_set(record, files=files_by_parent.get(parent, [])))
        refreshed.append(record)
    return refreshed


def _annotate_relations_with_capture_files(
    set_records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Use merged file timestamps for relation ordering without duplicating report files.

    Args:
        set_records: Sorted set rows, which normally omit their file collection.
        files: Merged file rows keyed to sets by ``relative_parent``.

    Returns:
        Relation-annotated set rows with temporary file collections removed.
    """

    files_by_parent: dict[str, list[dict[str, Any]]] = {}
    for file_record in files:
        parent = str(file_record.get("relative_parent") or "")
        if parent:
            files_by_parent.setdefault(parent, []).append(dict(file_record))

    relation_records: list[dict[str, Any]] = []
    injected_paths: set[str] = set()
    for item in set_records:
        record = dict(item)
        path = str(record.get("relative_set_path") or "")
        if not record.get("files") and path in files_by_parent:
            record["files"] = files_by_parent[path]
            injected_paths.add(path)
        relation_records.append(record)

    annotated = _annotate_spatial_set_relations(relation_records)
    for record in annotated:
        if str(record.get("relative_set_path") or "") in injected_paths:
            record.pop("files", None)
    return annotated


def _with_relation_findings(
    set_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Add cross-set relation findings and refresh each set status.

    Args:
        set_records: Spatially and combination-annotated set records.

    Returns:
        Cloned records with unique relation findings and matching review status.
    """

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
        for finding in _build_sorted_relation_findings(
            _mapping(record.get("extracted_metadata"))
        ):
            identity = (finding["category"], finding["message"])
            if identity not in existing:
                findings.append(finding)
                existing.add(identity)
        record["findings"] = findings
        record["status"] = "needs_review" if findings else "ready"
        updated.append(record)
    return updated


def _unique_records_by_string_key(
    records: Iterable[Mapping[str, Any]],
    key_name: str,
) -> list[dict[str, Any]]:
    """Deduplicate records by one stable string key.

    Args:
        records: Report records to copy and deduplicate.
        key_name: Field containing the stable identity.

    Returns:
        Keyed records in normalized identity order, retaining the first record per key.
        Unkeyed records follow in input order. All returned rows are copies.
    """

    by_key: dict[str, dict[str, Any]] = {}
    missing_key: list[dict[str, Any]] = []
    for record in records:
        item = dict(record)
        key = str(item.get(key_name) or "")
        if not key:
            missing_key.append(item)
            continue
        by_key.setdefault(key, item)
    return [by_key[key] for key in sorted(by_key)] + missing_key


def _merged_set_validation(
    set_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate reconciled set records into validation counts.

    Args:
        set_records: Final per-set records after cross-set reconciliation.

    Returns:
        Validation counts, finding summaries, priorities, and cloned set rows.
        Finding counts skip non-mapping entries and empty field values.
    """

    review_sets = [item for item in set_records if item.get("status") == "needs_review"]
    return {
        "set_count": len(set_records),
        "ready_set_count": len(set_records) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(
            finding["category"]
            for item in review_sets
            for finding in item.get("findings", [])
            if isinstance(finding, Mapping) and finding.get("category")
        ),
        "by_priority": sorted_string_counts(
            finding["priority"]
            for item in review_sets
            for finding in item.get("findings", [])
            if isinstance(finding, Mapping) and finding.get("priority")
        ),
        "by_set_flag": sorted_string_counts(
            flag for item in set_records for flag in item.get("set_flags") or []
        ),
        "sets": [dict(item) for item in set_records],
    }


def _suppress_split_findings_for_sorted_siblings(
    set_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Drop split findings fully covered by sibling sorted sets.

    Args:
        set_records: Reconciled sorted-set validation records.

    Returns:
        Cloned records whose split findings and statuses reflect sibling coverage.
    """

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
    return {text for block in blocks if (text := _text(block))}


def _sorted_metadata_summary(
    files: Sequence[Mapping[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate high-level counts across sorted metadata records.

    Args:
        files: Final per-file metadata records.
        set_validation: Reconciled validation counts and set records.

    Returns:
        File, size, role, extension, media, sidecar, extractor, and set-validation summaries.
    """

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
            "by_set_flag": dict(set_validation.get("by_set_flag") or {}),
        },
    }


__all__ = ["merge_sorted_metadata_report_payloads"]
