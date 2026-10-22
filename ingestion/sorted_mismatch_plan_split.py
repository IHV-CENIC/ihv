"""Route approved split-candidate objects into their reviewed block destinations.

The correction-plan builder delegates only ready ``split_block`` payloads here. Shared object
contracts live in :mod:`ingestion.sorted_mismatch_contracts`; ordinary one-block moves stay
with :mod:`ingestion.sorted_mismatch_plan_builder`.
"""

from __future__ import annotations

import json as _json
from dataclasses import dataclass as _dataclass
from dataclasses import field as _field
from typing import Any as _Any

from ingestion.prefixes import sorted_block_path_parts as _sorted_block_path_parts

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
from ingestion.sorted_mismatch_generated_objects import (
    record_generated_text_object as _record_generated_text_object,
)


@_dataclass
class _SplitPlanSession:
    """Retain validated source evidence and mutable progress for one split row.

    Attributes:
        state: Enclosing build session with root, listing capability, and accumulators.
        relative_path: Reviewed source-set path under the root.
        relative_suffix: Date, source, and set suffix used for child destinations.
        block_plans: Mapping-valued reviewed child plans in source order.
        source_prefix: Full source prefix used for the inventory listing.
        source_objects: Listed source records retained for summary counts.
        source_by_key: Last nonempty-key source record for each key.
        planned_source_keys: Source objects referenced by child plans.
        kept_source_keys: Referenced sources whose destination is the same key.
        planned_destinations: Number of planned object destinations, including repeats.
    """

    state: _SortedMismatchPlanningSession
    relative_path: str
    relative_suffix: str
    block_plans: list[dict[str, _Any]]
    source_prefix: str
    source_objects: list[dict[str, _Any]]
    source_by_key: dict[str, dict[str, _Any]]
    planned_source_keys: set[str] = _field(default_factory=set)
    kept_source_keys: set[str] = _field(default_factory=set)
    planned_destinations: int = 0


def add_split_candidate_plan(
    row: dict[str, str],
    *,
    state: _SortedMismatchPlanningSession,
) -> None:
    """Add object-level copy and delete work for one accepted split-candidate row.

    Args:
        row: Approved review-table row containing the split-plan JSON payload.
        state: Build session binding source root, listing capability, and accumulators.

    Raises:
        ValueError: If the review row or split-plan payload is invalid or references a missing
            source object.
    """

    session = _split_plan_session(row, state=state)
    for block_plan in session.block_plans:
        _add_split_block_plan(block_plan, session)
    _finalize_split_plan(session)


def _split_plan_session(
    row: dict[str, str],
    *,
    state: _SortedMismatchPlanningSession,
) -> _SplitPlanSession:
    """Validate one split row and load its complete source-object inventory.

    Args:
        row: Reviewed set path and serialized ready split plan.
        state: Enclosing session binding source root, listing capability, and accumulators.

    Returns:
        Split-local evidence and progress retaining the enclosing session.

    Raises:
        ValueError: If the path, ready split payload, or child-plan container is invalid.
    """
    relative_path = str(row.get("relative_set_path") or "").strip("/")
    path_block = str(row.get("path_block") or "").strip()
    parts = _sorted_block_path_parts(relative_path, path_block)
    split_plan = _split_plan_from_row(row)
    if split_plan.get("relative_set_path") != relative_path:
        raise ValueError(f"split plan path mismatch for {relative_path}")
    source_prefix = f"{state.root.prefix}/{relative_path}/"
    source_objects = state.list_objects(source_prefix, state.root)
    return _SplitPlanSession(
        state=state,
        relative_path=relative_path,
        relative_suffix=parts[1],
        block_plans=_split_block_plans(split_plan),
        source_prefix=source_prefix,
        source_objects=source_objects,
        source_by_key={
            str(item.get("Key") or ""): item
            for item in source_objects
            if str(item.get("Key") or "")
        },
    )


def _add_split_block_plan(
    block_plan: dict[str, _Any],
    session: _SplitPlanSession,
) -> None:
    """Add source-object and lineage-marker work for one reviewed split child."""
    block_id = str(block_plan.get("block_id") or "").strip()
    if not block_id:
        raise ValueError(f"split plan block is missing for {session.relative_path}")
    destination_prefix = _sorted_destination_prefix(
        session.state.root,
        block_id,
        session.relative_suffix,
    )
    session.state.destination_prefixes.add(destination_prefix)
    for source_relative_path in _split_source_paths(block_plan):
        _add_split_source_object(
            source_relative_path,
            destination_prefix=destination_prefix,
            session=session,
        )
    for marker in _lineage_markers(block_plan):
        _add_split_lineage_marker(
            marker,
            destination_prefix=destination_prefix,
            session=session,
        )


def _add_split_source_object(
    source_relative_path: str,
    *,
    destination_prefix: str,
    session: _SplitPlanSession,
) -> None:
    """Plan one split-child object destination and record its source disposition."""
    source_key = _source_key_for_relative_path(
        source_relative_path,
        relative_path=session.relative_path,
        root=session.state.root,
    )
    source = session.source_by_key.get(source_key)
    if source is None:
        raise ValueError(f"split source object is missing: {source_relative_path}")
    suffix = source_relative_path.removeprefix(f"{session.relative_path}/")
    destination_key = f"{destination_prefix}{suffix}"
    item = _record_planned_destination(
        session.state.planned_by_dest_key,
        source=source,
        source_key=source_key,
        destination_key=destination_key,
    )
    session.planned_destinations += 1
    session.planned_source_keys.add(source_key)
    if destination_key == source_key:
        session.kept_source_keys.add(source_key)
    else:
        session.state.copy_operations.append(item)


def _add_split_lineage_marker(
    marker: dict[str, _Any],
    *,
    destination_prefix: str,
    session: _SplitPlanSession,
) -> None:
    """Validate and add one generated split-child lineage marker."""
    file_name = str(marker.get("file_name") or "").strip("/")
    content = str(marker.get("content") or "")
    if not file_name or "/" in file_name or not content:
        raise ValueError(f"invalid split lineage marker for {session.relative_path}")
    _record_generated_text_object(
        session.state.generated_objects,
        destination_key=f"{destination_prefix}{file_name}",
        content=content,
        relation_type=str(marker.get("relation_type") or "split"),
    )


def _finalize_split_plan(session: _SplitPlanSession) -> None:
    """Record source deletion policy and the stable split summary entry."""
    if not session.planned_source_keys:
        raise ValueError(f"split plan has no source objects: {session.relative_path}")
    planned_delete_keys = session.planned_source_keys - session.kept_source_keys
    session.state.source_delete_keys.update(planned_delete_keys)
    session.state.kept_source_keys.update(session.kept_source_keys)
    session.state.source_prefixes.append(
        {
            "source": session.relative_path,
            "destination": ",".join(
                str(plan.get("block_id") or "").strip()
                for plan in session.block_plans
                if str(plan.get("block_id") or "").strip()
            ),
            "source_prefix": session.source_prefix,
            "destination_prefix": "",
            "operation": "object_split",
            "object_count": str(len(session.source_objects)),
            "planned_destination_count": str(session.planned_destinations),
            "planned_delete_count": str(len(planned_delete_keys)),
            "total_size": str(
                sum(int(item.get("Size") or 0) for item in session.source_objects)
            ),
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
