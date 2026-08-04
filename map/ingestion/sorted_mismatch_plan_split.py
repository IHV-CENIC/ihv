"""Route approved split-candidate objects into their reviewed block destinations.

The correction-plan builder delegates only ready ``split_block`` payloads here. Shared object
contracts live in :mod:`map.ingestion.sorted_mismatch_contracts`; ordinary one-block moves stay
with :mod:`map.ingestion.sorted_mismatch_plan_builder`.
"""

from __future__ import annotations

import json as _json
from typing import TYPE_CHECKING, Any as _Any

from map.ingestion.sorted_mismatch_contracts import (
    ObjectLister as _ObjectLister,
    SortedMismatchS3Root as _SortedMismatchS3Root,
    record_planned_destination as _record_planned_destination,
    sorted_destination_prefix as _sorted_destination_prefix,
)

if TYPE_CHECKING:
    from map.ingestion.sorted_mismatch_plan_builder import _SortedMismatchPlanState


def add_split_candidate_plan(
    row: dict[str, str],
    *,
    root: _SortedMismatchS3Root,
    list_objects: _ObjectLister,
    state: _SortedMismatchPlanState,
) -> None:
    """Add object-level copy and delete work for one accepted split-candidate row.

    Args:
        row: Approved review-table row containing the split-plan JSON payload.
        root: Bucket and prefix that contain the sorted source objects.
        list_objects: S3 listing callback supplied by the correction service.
        state: Mutable plan accumulators owned by the plan builder.

    Raises:
        ValueError: If the review row or split-plan payload is invalid or references a missing
            source object.
    """

    relative_path = str(row.get("relative_set_path") or "").strip("/")
    path_block = str(row.get("path_block") or "").strip()
    parts = relative_path.split("/", 1)
    if len(parts) != 2 or not path_block or parts[0] != path_block:
        raise ValueError(f"relative path does not start with path_block: {relative_path}")
    split_plan = _split_plan_from_row(row)
    if split_plan.get("relative_set_path") != relative_path:
        raise ValueError(f"split plan path mismatch for {relative_path}")
    source_prefix = f"{root.prefix}/{relative_path}/"
    source_objects = list_objects(source_prefix, root)
    source_by_key = {
        str(item.get("Key") or ""): item
        for item in source_objects
        if str(item.get("Key") or "")
    }
    keep_for_source: set[str] = set()
    planned_source_keys: set[str] = set()
    planned_destinations = 0
    for block_plan in _split_block_plans(split_plan):
        block_id = str(block_plan.get("block_id") or "").strip()
        if not block_id:
            raise ValueError(f"split plan block is missing for {relative_path}")
        destination_prefix = _sorted_destination_prefix(
            root,
            block_id,
            parts[1],
        )
        state.destination_prefixes.add(destination_prefix)
        for source_relative_path in _split_source_paths(block_plan):
            source_key = _source_key_for_relative_path(
                source_relative_path,
                relative_path=relative_path,
                root=root,
            )
            source = source_by_key.get(source_key)
            if source is None:
                raise ValueError(f"split source object is missing: {source_relative_path}")
            suffix = source_relative_path.removeprefix(f"{relative_path}/")
            destination_key = f"{destination_prefix}{suffix}"
            item = _record_planned_destination(
                state.planned_by_dest_key,
                source=source,
                source_key=source_key,
                destination_key=destination_key,
            )
            planned_destinations += 1
            planned_source_keys.add(source_key)
            if destination_key == source_key:
                keep_for_source.add(source_key)
            else:
                state.copy_operations.append(item)
        for marker in _lineage_markers(block_plan):
            file_name = str(marker.get("file_name") or "").strip("/")
            content = str(marker.get("content") or "")
            if not file_name or "/" in file_name or not content:
                raise ValueError(f"invalid split lineage marker for {relative_path}")
            destination_key = f"{destination_prefix}{file_name}"
            existing = next(
                (
                    item
                    for item in state.generated_objects
                    if item["destination_key"] == destination_key
                ),
                None,
            )
            if existing and existing["content"] != content:
                raise RuntimeError(f"planned generated-object collision: {destination_key}")
            if not existing:
                state.generated_objects.append(
                    {
                        "content": content,
                        "content_type": "text/plain; charset=utf-8",
                        "destination_key": destination_key,
                        "relation_type": str(marker.get("relation_type") or "split"),
                    }
                )
    if not planned_source_keys:
        raise ValueError(f"split plan has no source objects: {relative_path}")
    planned_delete_keys = planned_source_keys - keep_for_source
    state.source_delete_keys.update(planned_delete_keys)
    state.kept_source_keys.update(keep_for_source)
    state.source_prefixes.append(
        {
            "source": relative_path,
            "destination": ",".join(
                str(plan.get("block_id") or "").strip()
                for plan in _split_block_plans(split_plan)
                if str(plan.get("block_id") or "").strip()
            ),
            "source_prefix": source_prefix,
            "destination_prefix": "",
            "operation": "object_split",
            "object_count": str(len(source_objects)),
            "planned_destination_count": str(planned_destinations),
            "planned_delete_count": str(len(planned_delete_keys)),
            "total_size": str(sum(int(item.get("Size") or 0) for item in source_objects)),
        }
    )


def _split_plan_from_row(row: dict[str, str]) -> dict[str, _Any]:
    """Parse and validate the machine-readable split-candidate plan payload."""

    try:
        payload = _json.loads(str(row.get("split_candidate_plan_json") or "{}"))
    except _json.JSONDecodeError as exc:
        raise ValueError("split_candidate_plan_json is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("split_candidate_plan_json must be a JSON object")
    if payload.get("action") != "split_block":
        raise ValueError("split_candidate_plan_json is not a split_block plan")
    if payload.get("status") != "ready":
        raise ValueError(
            f"split_candidate_plan_json is not ready: {payload.get('status') or 'unknown'}"
        )
    return payload


def _split_block_plans(split_plan: dict[str, _Any]) -> list[dict[str, _Any]]:
    """Return validated block plan mappings from a split-candidate payload."""

    blocks = split_plan.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("split_candidate_plan_json has no block plans")
    return [block for block in blocks if isinstance(block, dict)]


def _split_source_paths(block_plan: dict[str, _Any]) -> list[str]:
    """Return media and sidecar paths referenced by one split block plan."""

    paths: set[str] = set()
    for key in ("media_relative_paths", "sidecar_relative_paths"):
        values = block_plan.get(key)
        if isinstance(values, list):
            paths.update(str(value).strip("/") for value in values if str(value).strip())
    return sorted(paths)


def _lineage_markers(block_plan: dict[str, _Any]) -> list[dict[str, _Any]]:
    """Return generated marker specifications from one split child plan."""

    values = block_plan.get("lineage_marker_files")
    if not isinstance(values, list):
        return []
    return [item for item in values if isinstance(item, dict)]


def _source_key_for_relative_path(
    source_relative_path: str,
    *,
    relative_path: str,
    root: _SortedMismatchS3Root,
) -> str:
    """Convert a split-plan relative path into an S3 key under the reviewed set."""

    source_relative_path = source_relative_path.strip("/")
    if not source_relative_path.startswith(f"{relative_path}/"):
        raise ValueError(
            f"split source object is outside the reviewed set: {source_relative_path}"
        )
    return f"{root.prefix}/{source_relative_path}"


__all__ = ["add_split_candidate_plan"]
