"""Assemble approved sorted-media mismatch correction plans.

This module owns row dispatch, ordinary spatial-discrepancy moves, and final plan ordering. It
delegates split-candidate object routing to :mod:`map.ingestion.sorted_mismatch_plan_split` and
uses shared S3 contracts from :mod:`map.ingestion.sorted_mismatch_contracts`.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Any as _Any

from map.ingestion.sorted_mismatch_contracts import (
    ObjectLister as _ObjectLister,
    SortedMismatchCorrectionPlan as _SortedMismatchCorrectionPlan,
    SortedMismatchS3Root as _SortedMismatchS3Root,
    record_planned_destination as _record_planned_destination,
    sorted_destination_prefix as _sorted_destination_prefix,
)
from map.ingestion.sorted_mismatch_plan_split import (
    add_split_candidate_plan as _add_split_candidate_plan,
)
from map.ingestion.sorted_mismatch_plan_lineage import (
    add_combination_marker_plan as _add_combination_marker_plan,
)


@_dataclass
class _SortedMismatchPlanState:
    """Mutable accumulators shared while building one correction plan."""

    source_prefixes: list[dict[str, str]]
    destination_prefixes: set[str]
    planned_by_dest_key: dict[str, dict[str, _Any]]
    copy_operations: list[dict[str, _Any]]
    generated_objects: list[dict[str, str]]
    source_delete_keys: set[str]
    kept_source_keys: set[str]


def build_sorted_mismatch_correction_plan(
    rows: list[dict[str, str]],
    root: _SortedMismatchS3Root,
    list_objects: _ObjectLister,
) -> _SortedMismatchCorrectionPlan:
    """Build a deterministic object-copy and delete plan from approved mismatch rows.

    Args:
        rows: Approved spatial-discrepancy or split-candidate review rows.
        root: Bucket and prefix containing the sorted-media objects.
        list_objects: S3 listing callback used to resolve each approved source set.

    Returns:
        A stable correction plan with source, destination, copy, and deletion operations.

    Raises:
        ValueError: If an approved row has an unsupported category or invalid path data.
    """

    state = _SortedMismatchPlanState(
        source_prefixes=[],
        destination_prefixes=set(),
        planned_by_dest_key={},
        copy_operations=[],
        generated_objects=[],
        source_delete_keys=set(),
        kept_source_keys=set(),
    )
    for row in rows:
        category = str(row.get("finding_category") or "").strip()
        if str(row.get("relation_type") or "").strip() == "combination":
            _add_combination_marker_plan(row, root=root, state=state)
            continue
        if category == "split_candidate":
            _add_split_candidate_plan(
                row,
                root=root,
                list_objects=list_objects,
                state=state,
            )
            continue
        if category != "spatial_discrepancy":
            relative_path = str(row.get("relative_set_path") or "").strip("/")
            raise ValueError(f"unsupported finding category for {relative_path}: {category}")
        _add_spatial_discrepancy_plan(
            row,
            root=root,
            list_objects=list_objects,
            state=state,
        )
    return _SortedMismatchCorrectionPlan(
        copy_operations=state.copy_operations,
        generated_objects=state.generated_objects,
        source_prefixes=state.source_prefixes,
        destination_prefixes=sorted(state.destination_prefixes),
        kept_source_keys=sorted(key for key in state.kept_source_keys if key),
        planned_by_dest_key=state.planned_by_dest_key,
        source_delete_keys=sorted(key for key in state.source_delete_keys if key),
    )


def _add_spatial_discrepancy_plan(
    row: dict[str, str],
    *,
    root: _SortedMismatchS3Root,
    list_objects: _ObjectLister,
    state: _SortedMismatchPlanState,
) -> None:
    """Add prefix-sync and destination evidence for one ordinary spatial discrepancy."""

    relative_path = str(row.get("relative_set_path") or "").strip("/")
    path_block = str(row.get("path_block") or "").strip()
    suggested_block = str(row.get("gps_suggested_block") or "").strip()
    parts = relative_path.split("/", 1)
    if len(parts) != 2 or not path_block or parts[0] != path_block:
        raise ValueError(f"relative path does not start with path_block: {relative_path}")
    if not suggested_block or suggested_block == path_block:
        raise ValueError(f"invalid suggested block for {relative_path}: {suggested_block}")
    destination_path = f"{suggested_block}/{parts[1]}"
    source_prefix = f"{root.prefix}/{relative_path}/"
    destination_prefix = _sorted_destination_prefix(
        root,
        suggested_block,
        parts[1],
    )
    source_objects = list_objects(source_prefix, root)
    state.source_prefixes.append(
        {
            "source": relative_path,
            "destination": destination_path,
            "source_prefix": source_prefix,
            "destination_prefix": destination_prefix,
            "operation": "prefix_sync",
            "object_count": str(len(source_objects)),
            "total_size": str(sum(int(item.get("Size") or 0) for item in source_objects)),
        }
    )
    state.source_delete_keys.update(str(item.get("Key") or "") for item in source_objects)
    if not source_objects:
        return
    state.destination_prefixes.add(destination_prefix)
    for source in source_objects:
        source_key = str(source.get("Key") or "")
        suffix = source_key.removeprefix(source_prefix)
        destination_key = f"{destination_prefix}{suffix}"
        _record_planned_destination(
            state.planned_by_dest_key,
            source=source,
            source_key=source_key,
            destination_key=destination_key,
        )


__all__ = ["build_sorted_mismatch_correction_plan"]
