"""Merge and envelope helpers for sorted-media metadata reports."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from datetime import datetime
import re
from typing import Any

from map.ingestion.extractor_execution import extractor_output_summary
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake_paths import set_id_for_path as _set_id_for_path

_I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)
_I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60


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
    set_records, grouped_paths = _group_adjacent_i360_validation_sets(set_records)
    files = _replace_grouped_i360_file_parents(files, grouped_paths)
    set_records = _suppress_split_findings_for_sorted_siblings(set_records)
    set_validation = _merged_set_validation(set_records)
    return metadata_report_payload(
        bucket,
        sorted_prefix,
        uri,
        files,
        set_validation,
    )


def _group_adjacent_i360_validation_sets(
    set_records: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, dict[str, Any]]]]:
    """Merge ready same-day/same-block I360 validation rows by adjacent filename time."""

    records = [deepcopy(dict(record)) for record in set_records]
    members = [
        member for record in records if (member := _i360_validation_member(record)) is not None
    ]
    merged_by_record_id: dict[int, dict[str, Any]] = {}
    grouped_paths: dict[str, tuple[str, dict[str, Any]]] = {}
    for cluster in _i360_validation_clusters(members):
        if len(cluster) < 2:
            continue
        merged = _merge_i360_validation_cluster(cluster)
        path_metadata = dict(merged["path_metadata"])
        for member in cluster:
            original_path = str(member["record"].get("relative_set_path") or "")
            grouped_paths[original_path] = (str(merged["relative_set_path"]), path_metadata)
            merged_by_record_id[id(member["record"])] = merged

    result: list[dict[str, Any]] = []
    emitted_merged_ids: set[int] = set()
    for record in records:
        merged = merged_by_record_id.get(id(record))
        if merged is None:
            result.append(record)
        elif id(merged) not in emitted_merged_ids:
            result.append(merged)
            emitted_merged_ids.add(id(merged))
    return sorted(
        result, key=lambda item: str(item.get("relative_set_path") or "")
    ), grouped_paths


def _i360_validation_member(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return normalized evidence for one ready I360 sorted-validation row."""

    if str(record.get("status") or "") != "ready":
        return None
    if str(record.get("asset_class") or "") != "i360_row_video":
        return None
    path_metadata = _mapping(record.get("path_metadata"))
    extracted = _mapping(record.get("extracted_metadata"))
    spatial = _mapping(extracted.get("spatial_assignment"))
    capture_date = _text(path_metadata.get("capture_date"))
    block_id = _text(spatial.get("block_id"))
    relative_set_path = _text(record.get("relative_set_path"))
    match = _I360_SEGMENT_SET_RE.match(relative_set_path)
    if not match or not capture_date or not block_id:
        return None
    try:
        start_at = datetime.strptime(
            f"{match.group('date')}{match.group('time')}",
            "%Y%m%d%H%M%S",
        )
    except ValueError:
        return None
    return {
        "record": record,
        "path_metadata": path_metadata,
        "capture_date": capture_date,
        "block_id": block_id,
        "parent": match.group("parent"),
        "token": f"{match.group('date')}_{match.group('time')}_{match.group('seq')}",
        "start_at": start_at,
    }


def _i360_validation_clusters(
    members: Sequence[Mapping[str, Any]],
) -> list[list[dict[str, Any]]]:
    """Return adjacent timestamp clusters partitioned by I360 capture date and block."""

    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for member in members:
        groups.setdefault(
            (str(member["capture_date"]), str(member["block_id"])),
            [],
        ).append(dict(member))
    clusters: list[list[dict[str, Any]]] = []
    for group in groups.values():
        current: list[dict[str, Any]] = []
        for member in sorted(group, key=lambda item: item["start_at"]):
            if (
                not current
                or (member["start_at"] - current[-1]["start_at"]).total_seconds()
                <= _I360_MAX_SEGMENT_GAP_SECONDS
            ):
                current.append(member)
                continue
            clusters.append(current)
            current = [member]
        if current:
            clusters.append(current)
    return clusters


def _merge_i360_validation_cluster(cluster: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return one merged sorted-validation row for an actionable I360 video set."""

    first = cluster[0]
    last = cluster[-1]
    set_name = f"{first['token']}--{last['token']}"
    relative_set_path = f"{first['parent']}/{set_name}"
    path_metadata = dict(first["path_metadata"])
    path_metadata.update({"source": "i360", "set_name": set_name})
    member_records = [member["record"] for member in cluster]
    merged = deepcopy(dict(first["record"]))
    extracted = dict(merged.get("extracted_metadata") or {})
    extracted["i360_action_group"] = _i360_validation_group_payload(
        cluster,
        relative_set_path=relative_set_path,
        set_name=set_name,
    )
    merged.update(
        {
            "relative_set_path": relative_set_path,
            "file_count": sum(int(record.get("file_count") or 0) for record in member_records),
            "total_size": sum(int(record.get("total_size") or 0) for record in member_records),
            "by_role": _combined_by_role(member_records),
            "path_metadata": path_metadata,
            "extracted_metadata": extracted,
            "findings": [],
            "status": "ready",
        }
    )
    return merged


def _replace_grouped_i360_file_parents(
    files: Sequence[Mapping[str, Any]],
    grouped_paths: Mapping[str, tuple[str, Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Point file records at the merged validation path that owns their set evidence."""

    replaced: list[dict[str, Any]] = []
    for file_record in files:
        record = dict(file_record)
        grouped = grouped_paths.get(_text(record.get("relative_parent")))
        if grouped:
            relative_parent, path_metadata = grouped
            record["relative_parent"] = relative_parent
            record["path_metadata"] = dict(path_metadata)
        replaced.append(record)
    return replaced


def _combined_by_role(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Return summed file-role counts across records merged into one I360 action set."""

    counts: dict[str, int] = {}
    for record in records:
        for role, count in _mapping(record.get("by_role")).items():
            try:
                counts[str(role)] = counts.get(str(role), 0) + int(count)
            except (TypeError, ValueError):
                continue
    return dict(sorted(counts.items()))


def _i360_validation_group_payload(
    cluster: Sequence[Mapping[str, Any]],
    *,
    relative_set_path: str,
    set_name: str,
) -> dict[str, Any]:
    """Return the grouped-video audit record carried by sorted review artifacts."""

    first = cluster[0]
    capture_date = str(first["capture_date"])
    return {
        "action": "group_i360_videos",
        "group_id": _set_id_for_path("i360", capture_date, set_name, relative_set_path),
        "group_kind": "i360_same_block_adjacent_videos",
        "grouped_for": "moves_and_actions",
        "block_id": str(first["block_id"]),
        "capture_date": capture_date,
        "relative_set_path": relative_set_path,
        "max_gap_seconds": _I360_MAX_SEGMENT_GAP_SECONDS,
        "member_relative_set_paths": [
            _text(member["record"].get("relative_set_path")) for member in cluster
        ],
        "segments": [
            {
                "relative_set_path": _text(member["record"].get("relative_set_path")),
                "start_at": member["start_at"].isoformat(),
                "gap_from_previous_seconds": (
                    round(
                        (member["start_at"] - cluster[index - 1]["start_at"]).total_seconds(),
                        3,
                    )
                    if index
                    else None
                ),
                "spatial_assignment": dict(
                    _mapping(
                        _mapping(member["record"].get("extracted_metadata")).get(
                            "spatial_assignment"
                        )
                    )
                ),
            }
            for index, member in enumerate(cluster)
        ],
    }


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
    capture_date = _text(path_metadata.get("capture_date"))
    source = _text(path_metadata.get("source"))
    set_name = _text(path_metadata.get("set_name"))
    if not capture_date or not source or not set_name:
        return None
    return (capture_date, source, set_name)


def _split_candidate_blocks(set_record: Mapping[str, Any]) -> set[str]:
    extracted = _mapping(set_record.get("extracted_metadata"))
    split_candidate = _mapping(extracted.get("split_candidate"))
    if not split_candidate.get("candidate"):
        return set()
    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, Sequence) or isinstance(blocks, str):
        return set()
    return {_text(block) for block in blocks if _text(block)}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    return str(value or "").strip()


__all__ = [
    "merge_sorted_metadata_report_payloads",
    "metadata_report_payload",
    "sorted_metadata_summary",
]
