"""Plan object moves for approved sorted-media mismatch corrections."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
from typing import Any


@dataclass(frozen=True)
class SortedMismatchS3Root:
    """S3 bucket and sorted-media root prefix used for correction planning."""

    bucket: str
    prefix: str


@dataclass(frozen=True)
class SortedMismatchCorrectionPlan:
    """Planned object-level work for one sorted mismatch correction run."""

    copy_operations: list[dict[str, Any]]
    source_prefixes: list[dict[str, str]]
    destination_prefixes: list[str]
    kept_source_keys: list[str]
    planned_by_dest_key: dict[str, dict[str, Any]]
    source_delete_keys: list[str]


ObjectLister = Callable[[str, SortedMismatchS3Root], list[dict[str, Any]]]


def build_sorted_mismatch_correction_plan(
    rows: list[dict[str, str]],
    root: SortedMismatchS3Root,
    list_objects: ObjectLister,
) -> SortedMismatchCorrectionPlan:
    """Build a deterministic object-copy/delete plan from approved mismatch rows."""

    source_prefixes: list[dict[str, str]] = []
    destination_prefixes: set[str] = set()
    planned_by_dest_key: dict[str, dict[str, Any]] = {}
    copy_operations: list[dict[str, Any]] = []
    source_delete_keys: set[str] = set()
    kept_source_keys: set[str] = set()
    for row in rows:
        relative_path = str(row.get("relative_set_path") or "").strip("/")
        path_block = str(row.get("path_block") or "").strip()
        suggested_block = str(row.get("gps_suggested_block") or "").strip()
        category = str(row.get("finding_category") or "").strip()
        if category == "split_candidate":
            _add_split_candidate_plan(
                row,
                root=root,
                list_objects=list_objects,
                source_prefixes=source_prefixes,
                destination_prefixes=destination_prefixes,
                planned_by_dest_key=planned_by_dest_key,
                copy_operations=copy_operations,
                source_delete_keys=source_delete_keys,
                kept_source_keys=kept_source_keys,
            )
            continue
        if category != "spatial_discrepancy":
            raise ValueError(f"unsupported finding category for {relative_path}: {category}")
        parts = relative_path.split("/", 1)
        if len(parts) != 2 or not path_block or parts[0] != path_block:
            raise ValueError(f"relative path does not start with path_block: {relative_path}")
        if not suggested_block or suggested_block == path_block:
            raise ValueError(f"invalid suggested block for {relative_path}: {suggested_block}")
        destination_path = f"{suggested_block}/{parts[1]}"
        source_prefix = f"{root.prefix}/{relative_path}/"
        destination_prefix = f"{root.prefix}/{destination_path}/"
        source_objects = list_objects(source_prefix, root)
        source_prefixes.append(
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
        source_delete_keys.update(str(item.get("Key") or "") for item in source_objects)
        if not source_objects:
            continue
        destination_prefixes.add(destination_prefix)
        for source in source_objects:
            source_key = str(source.get("Key") or "")
            suffix = source_key.removeprefix(source_prefix)
            destination_key = f"{destination_prefix}{suffix}"
            _add_planned_destination(
                planned_by_dest_key,
                source=source,
                source_key=source_key,
                destination_key=destination_key,
            )
    return SortedMismatchCorrectionPlan(
        copy_operations=copy_operations,
        source_prefixes=source_prefixes,
        destination_prefixes=sorted(destination_prefixes),
        kept_source_keys=sorted(key for key in kept_source_keys if key),
        planned_by_dest_key=planned_by_dest_key,
        source_delete_keys=sorted(key for key in source_delete_keys if key),
    )


def same_object(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Return whether two S3 object payloads have matching size and ETag."""

    return same_size(left, right) and _clean_etag(left.get("ETag")) == _clean_etag(
        right.get("ETag")
    )


def same_size(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Return whether two S3 object payloads report the same byte size."""

    return int(left.get("Size") or left.get("ContentLength") or 0) == int(
        right.get("Size") or right.get("ContentLength") or 0
    )


def _add_split_candidate_plan(
    row: dict[str, str],
    *,
    root: SortedMismatchS3Root,
    list_objects: ObjectLister,
    source_prefixes: list[dict[str, str]],
    destination_prefixes: set[str],
    planned_by_dest_key: dict[str, dict[str, Any]],
    copy_operations: list[dict[str, Any]],
    source_delete_keys: set[str],
    kept_source_keys: set[str],
) -> None:
    """Add object-level copy/delete work for one accepted split-candidate row."""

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
        destination_path = f"{block_id}/{parts[1]}"
        destination_prefix = f"{root.prefix}/{destination_path}/"
        destination_prefixes.add(destination_prefix)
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
            item = _add_planned_destination(
                planned_by_dest_key,
                source=source,
                source_key=source_key,
                destination_key=destination_key,
            )
            planned_destinations += 1
            planned_source_keys.add(source_key)
            if destination_key == source_key:
                keep_for_source.add(source_key)
            else:
                copy_operations.append(item)
    if not planned_source_keys:
        raise ValueError(f"split plan has no source objects: {relative_path}")
    planned_delete_keys = planned_source_keys - keep_for_source
    source_delete_keys.update(planned_delete_keys)
    kept_source_keys.update(keep_for_source)
    source_prefixes.append(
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


def _split_plan_from_row(row: dict[str, str]) -> dict[str, Any]:
    """Parse and validate the machine-readable split-candidate plan payload."""

    try:
        payload = json.loads(str(row.get("split_candidate_plan_json") or "{}"))
    except json.JSONDecodeError as exc:
        raise ValueError("split_candidate_plan_json is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("split_candidate_plan_json must be a JSON object")
    if payload.get("action") != "split_block":
        raise ValueError("split_candidate_plan_json is not a split_block plan")
    if payload.get("status") != "ready":
        raise ValueError(
            "split_candidate_plan_json is not ready: "
            f"{payload.get('status') or 'unknown'}"
        )
    return payload


def _split_block_plans(split_plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Return validated block plan mappings from a split-candidate payload."""

    blocks = split_plan.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("split_candidate_plan_json has no block plans")
    return [block for block in blocks if isinstance(block, dict)]


def _split_source_paths(block_plan: dict[str, Any]) -> list[str]:
    """Return media and sidecar paths referenced by one split block plan."""

    paths: set[str] = set()
    for key in ("media_relative_paths", "sidecar_relative_paths"):
        values = block_plan.get(key)
        if isinstance(values, list):
            paths.update(str(value).strip("/") for value in values if str(value).strip())
    return sorted(paths)


def _source_key_for_relative_path(
    source_relative_path: str,
    *,
    relative_path: str,
    root: SortedMismatchS3Root,
) -> str:
    """Convert a split-plan relative path into an S3 key under the reviewed set."""

    source_relative_path = source_relative_path.strip("/")
    if not source_relative_path.startswith(f"{relative_path}/"):
        raise ValueError(
            "split source object is outside the reviewed set: "
            f"{source_relative_path}"
        )
    return f"{root.prefix}/{source_relative_path}"


def _add_planned_destination(
    planned_by_dest_key: dict[str, dict[str, Any]],
    *,
    source: dict[str, Any],
    source_key: str,
    destination_key: str,
) -> dict[str, Any]:
    """Add one destination object and reject conflicting planned writes."""

    existing = planned_by_dest_key.get(destination_key)
    if existing and not same_object(existing["source"], source):
        raise RuntimeError(f"planned destination collision: {destination_key}")
    item = {
        "source": source,
        "source_key": source_key,
        "destination_key": destination_key,
    }
    planned_by_dest_key[destination_key] = item
    return item


def _clean_etag(value: Any) -> str:
    """Return a comparable ETag string from AWS CLI object payloads."""

    return str(value or "").strip('"')


__all__ = [
    "ObjectLister",
    "SortedMismatchCorrectionPlan",
    "SortedMismatchS3Root",
    "build_sorted_mismatch_correction_plan",
    "same_object",
    "same_size",
]
