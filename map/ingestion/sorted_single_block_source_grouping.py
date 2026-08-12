"""Group sorted loose-source validation rows by source, day, and field block."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
import re
from typing import Any

from map.ingestion.spatial_assignment_contract import (
    BlockAssignment as _BlockAssignment,
    block_assignment_payload as _block_assignment_payload,
)
from map.ingestion.spatial_capture_boundary_policy import SINGLE_BLOCK_SOURCE_TOKENS
from map.ingestion.unsorted_intake_paths import set_id_for_path
from map.ingestion.value_helpers import mapping_or_empty as _mapping


def group_sorted_single_block_source_sets(
    set_records: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, dict[str, Any]]]]:
    """Merge ready sorted rows into one normalized source/day/block record."""

    records = [deepcopy(dict(item)) for item in set_records]
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    passthrough: list[dict[str, Any]] = []
    for record in records:
        key = _group_key(record)
        if key is None:
            passthrough.append(record)
        else:
            groups.setdefault(key, []).append(record)
    grouped_paths: dict[str, tuple[str, dict[str, Any]]] = {}
    grouped: list[dict[str, Any]] = []
    for key, members in sorted(groups.items()):
        if len(members) == 1:
            grouped.append(members[0])
            continue
        merged = _merge_group(members, source=key[0], capture_date=key[1], block_id=key[2])
        path_metadata = dict(merged["path_metadata"])
        for member in members:
            grouped_paths[str(member.get("relative_set_path") or "")] = (
                str(merged["relative_set_path"]),
                path_metadata,
            )
        grouped.append(merged)
    return (
        sorted(
            [*passthrough, *grouped],
            key=lambda item: str(item.get("relative_set_path") or ""),
        ),
        grouped_paths,
    )


def replace_grouped_file_parents(
    files: Sequence[Mapping[str, Any]],
    grouped_paths: Mapping[str, tuple[str, Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Point files at the normalized daily set that owns their validation."""

    replaced: list[dict[str, Any]] = []
    for file_record in files:
        record = dict(file_record)
        grouped = grouped_paths.get(str(record.get("relative_parent") or ""))
        if grouped:
            record["relative_parent"] = grouped[0]
            record["path_metadata"] = dict(grouped[1])
        replaced.append(record)
    return replaced


def _group_key(record: Mapping[str, Any]) -> tuple[str, str, str] | None:
    if str(record.get("status") or "") != "ready":
        return None
    path = _mapping(record.get("path_metadata"))
    source = str(path.get("source") or "").lower()
    capture_date = str(path.get("capture_date") or "")
    path_block = str(path.get("block_id") or "")
    spatial = _mapping(_mapping(record.get("extracted_metadata")).get("spatial_assignment"))
    assigned_block = str(spatial.get("block_id") or "")
    if source not in SINGLE_BLOCK_SOURCE_TOKENS or not capture_date or not path_block:
        return None
    if assigned_block and assigned_block != path_block:
        return None
    return (source, capture_date, path_block)


def _merge_group(
    records: Sequence[Mapping[str, Any]],
    *,
    source: str,
    capture_date: str,
    block_id: str,
) -> dict[str, Any]:
    members = sorted(records, key=lambda item: str(item.get("relative_set_path") or ""))
    first = deepcopy(dict(members[0]))
    set_name = f"{source}-{capture_date}-{_slug(block_id)}"
    relative_set_path = f"{block_id}/{capture_date}/{source}/{set_name}"
    path_metadata = dict(_mapping(first.get("path_metadata")))
    path_metadata.update(
        {
            "block_id": block_id,
            "capture_date": capture_date,
            "source": source,
            "set_name": set_name,
            "review_notes": [],
        }
    )
    extracted = dict(_mapping(first.get("extracted_metadata")))
    group_id = set_id_for_path(source, capture_date, set_name, relative_set_path)
    group_payload = {
        "action": "group_source_media_by_day_and_block",
        "group_id": group_id,
        "group_kind": "single_block_source_day",
        "grouped_for": "sorted_validation_and_actions",
        "source": source,
        "block_id": block_id,
        "capture_date": capture_date,
        "relative_set_path": relative_set_path,
        "member_relative_set_paths": [
            str(member.get("relative_set_path") or "") for member in members
        ],
    }
    extracted["source_day_block_group"] = group_payload
    if source == "i360":
        extracted["i360_action_group"] = group_payload
    extracted["spatial_assignment"] = _merged_assignment(members, block_id=block_id)
    first.update(
        {
            "relative_set_path": relative_set_path,
            "set_prefix": _group_set_prefix(
                str(first.get("set_prefix") or ""),
                relative_set_path,
            ),
            "status": "ready",
            "file_count": sum(int(item.get("file_count") or 0) for item in members),
            "total_size": sum(int(item.get("total_size") or 0) for item in members),
            "by_role": dict(
                sorted(
                    sum(
                        (Counter(_mapping(item.get("by_role"))) for item in members),
                        Counter(),
                    ).items()
                )
            ),
            "path_metadata": path_metadata,
            "extracted_metadata": extracted,
            "findings": [],
        }
    )
    return first


def _merged_assignment(
    records: Sequence[Mapping[str, Any]],
    *,
    block_id: str,
) -> dict[str, object]:
    assignments = [
        _mapping(_mapping(item.get("extracted_metadata")).get("spatial_assignment"))
        for item in records
    ]
    assignment = _BlockAssignment(
        block_id=block_id,
        route_boundary_id=None,
        suggested_block_id=block_id,
        assignment_confidence=(
            "high"
            if all(item.get("assignment_confidence") == "high" for item in assignments)
            else "medium"
        ),
        assignment_method="single_block_source_day_group",
        point_count=sum(int(item.get("point_count") or 0) for item in assignments),
        block_counts={
            block_id: sum(
                int(_mapping(item.get("block_counts")).get(block_id) or 0)
                for item in assignments
            )
        },
        route_boundary_counts={},
        unmatched_point_count=sum(
            int(item.get("unmatched_point_count") or 0) for item in assignments
        ),
    )
    return _block_assignment_payload(assignment) | {
        "member_assignment_count": len(assignments)
    }


def _group_set_prefix(set_prefix: str, relative_set_path: str) -> str:
    marker = "/BLOCKS/"
    if marker in set_prefix:
        return set_prefix.split(marker, 1)[0] + marker + relative_set_path
    return relative_set_path


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "unknown"


__all__ = ["group_sorted_single_block_source_sets", "replace_grouped_file_parents"]
