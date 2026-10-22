"""Assemble approved sorted-media mismatch correction plans.

This module owns row dispatch, ordinary spatial-discrepancy moves, and final plan ordering. It
delegates split-candidate object routing to :mod:`ingestion.sorted_mismatch_plan_split` and
uses shared S3 contracts from :mod:`ingestion.sorted_mismatch_contracts`.
"""

from __future__ import annotations

from ingestion.prefixes import sorted_location_prefix

from ingestion.prefixes import sorted_block_path_parts as _sorted_block_path_parts

from ingestion.sorted_mismatch_contracts import (
    ObjectLister as _ObjectLister,
)
from ingestion.sorted_mismatch_contracts import (
    SortedMismatchCorrectionPlan as _SortedMismatchCorrectionPlan,
)
from ingestion.sorted_mismatch_contracts import (
    SortedMismatchPlanningSession as _SortedMismatchPlanningSession,
)
from ingestion.sorted_mismatch_contracts import (
    SortedMismatchS3Root as _SortedMismatchS3Root,
)
from ingestion.sorted_mismatch_contracts import (
    record_planned_destination as _record_planned_destination,
)
from ingestion.sorted_mismatch_contracts import (
    sorted_destination_prefix as _sorted_destination_prefix,
)
from ingestion.sorted_mismatch_plan_lineage import (
    add_combination_marker_plan as _add_combination_marker_plan,
)
from ingestion.sorted_mismatch_plan_duplicate import (
    add_duplicate_cleanup_plan as _add_duplicate_cleanup_plan,
)
from ingestion.sorted_mismatch_plan_split import (
    add_split_candidate_plan as _add_split_candidate_plan,
)


def build_sorted_mismatch_correction_plan(
    rows: list[dict[str, str]],
    root: _SortedMismatchS3Root,
    list_objects: _ObjectLister,
) -> _SortedMismatchCorrectionPlan:
    """Build a deterministic object-copy and delete plan from approved mismatch rows.

    Args:
        rows: Approved move, split, combination-marker, or duplicate-retirement rows.
        root: Bucket and prefix containing the sorted-media objects.
        list_objects: S3 listing callback used to resolve each approved source set.

    Returns:
        A stable correction plan with source, destination, copy, and deletion operations.

    Raises:
        ValueError: If an approved row has an unsupported category or invalid path data.
        RuntimeError: If planned destinations or generated content conflict.
    """

    state = _SortedMismatchPlanningSession(root=root, list_objects=list_objects)
    for row in rows:
        category = str(row.get("finding_category") or "").strip()
        relation_type = str(row.get("relation_type") or "").strip()
        if relation_type == "combination":
            _add_combination_marker_plan(row, state=state)
            continue
        if relation_type == "duplicate_cleanup":
            _add_duplicate_cleanup_plan(row, state=state)
            continue
        if category == "split_candidate":
            _add_split_candidate_plan(row, state=state)
            continue
        if category != "spatial_discrepancy":
            relative_path = str(row.get("relative_set_path") or "").strip("/")
            raise ValueError(f"unsupported finding category for {relative_path}: {category}")
        _add_spatial_discrepancy_plan(row, state=state)
    return state.correction_plan()


def _add_spatial_discrepancy_plan(
    row: dict[str, str],
    *,
    state: _SortedMismatchPlanningSession,
) -> None:
    """Add prefix-sync and destination evidence for one spatial discrepancy.

    Args:
        row: Reviewed source path, current block, and proposed destination block.
        state: Build session binding source root, listing capability, and accumulators.

    Raises:
        ValueError: If the path or proposed destination is invalid.
        RuntimeError: If distinct source objects collide at a planned destination.
    """

    relative_path = str(row.get("relative_set_path") or "").strip("/")
    path_block = str(row.get("path_block") or "").strip()
    suggested_block = str(row.get("gps_suggested_block") or "").strip()
    parts = _sorted_block_path_parts(relative_path, path_block)
    if not suggested_block or suggested_block == path_block:
        raise ValueError(f"invalid suggested block for {relative_path}: {suggested_block}")
    destination_path = sorted_location_prefix("IHV/SORTED", suggested_block).removeprefix(
        "IHV/SORTED/"
    )
    if not relative_path.startswith("BLOCKS/"):
        destination_path = destination_path.removeprefix("BLOCKS/")
    destination_path += parts[1]
    source_prefix = f"{state.root.prefix}/{relative_path}/"
    destination_prefix = _sorted_destination_prefix(
        state.root,
        suggested_block,
        parts[1],
    )
    source_objects = state.list_objects(source_prefix, state.root)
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
