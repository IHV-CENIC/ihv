"""Build complete approved move, split, and combination-marker correction plans.

Private split sessions bind source evidence to routing, lineage markers, source retention,
and summaries. Shared object contracts and generated-object collision rules retain their
owners. Duplicate-retirement evidence remains shared with execution verification.
"""

from __future__ import annotations

import json as _json
from dataclasses import dataclass as _dataclass, field as _field
from typing import Any as _Any

from ingestion.storage.prefixes import sorted_location_prefix
from ingestion.storage.prefixes import sorted_block_path_parts as _sorted_block_path_parts
from ingestion.sorting.sorted_mismatch_contracts import (
    ObjectLister as _ObjectLister,
    SortedMismatchCorrectionPlan as _SortedMismatchCorrectionPlan,
    SortedMismatchPlanningSession as _SortedMismatchPlanningSession,
    SortedMismatchS3Root as _SortedMismatchS3Root,
    record_planned_destination as _record_planned_destination,
    sorted_destination_prefix as _sorted_destination_prefix,
)
from ingestion.sorting.sorted_mismatch_generated_objects import (
    record_generated_text_object as _record_generated_text_object,
)
from ingestion.sorting.sorted_mismatch_plan_duplicate import (
    add_duplicate_cleanup_plan as _add_duplicate_cleanup_plan,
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

    @classmethod
    def from_row(
        cls,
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
        return cls(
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

    def plan(self) -> None:
        """Route every reviewed child before finalizing source retention and summary counts."""
        for block_plan in self.block_plans:
            self.add_block(block_plan)
        self.finalize()

    def add_block(
        self,
        block_plan: dict[str, _Any],
    ) -> None:
        """Add source-object and lineage-marker work for one reviewed split child.

        Args:
            block_plan: Reviewed child destination, source paths, and lineage markers.

        Raises:
            ValueError: If the child has no block or references invalid source evidence.
            RuntimeError: If a destination conflicts with prior planned content.
        """
        block_id = str(block_plan.get("block_id") or "").strip()
        if not block_id:
            raise ValueError(f"split plan block is missing for {self.relative_path}")
        destination_prefix = _sorted_destination_prefix(
            self.state.root,
            block_id,
            self.relative_suffix,
        )
        self.state.destination_prefixes.add(destination_prefix)
        for source_relative_path in _split_source_paths(block_plan):
            self.add_source(
                source_relative_path,
                destination_prefix=destination_prefix,
            )
        for marker in _lineage_markers(block_plan):
            self.add_lineage(
                marker,
                destination_prefix=destination_prefix,
            )

    def add_source(
        self,
        source_relative_path: str,
        *,
        destination_prefix: str,
    ) -> None:
        """Plan one split-child destination and record its source disposition.

        Args:
            source_relative_path: Reviewed media or sidecar path within this source set.
            destination_prefix: Child destination prefix under the sorted root.

        Raises:
            ValueError: If the source lies outside this set or is absent from its inventory.
            RuntimeError: If a distinct source already targets the destination.
        """
        source_key = _source_key_for_relative_path(
            source_relative_path,
            relative_path=self.relative_path,
            root=self.state.root,
        )
        source = self.source_by_key.get(source_key)
        if source is None:
            raise ValueError(f"split source object is missing: {source_relative_path}")
        suffix = source_relative_path.removeprefix(f"{self.relative_path}/")
        destination_key = f"{destination_prefix}{suffix}"
        item = _record_planned_destination(
            self.state.planned_by_dest_key,
            source=source,
            source_key=source_key,
            destination_key=destination_key,
        )
        self.planned_destinations += 1
        self.planned_source_keys.add(source_key)
        if destination_key == source_key:
            self.kept_source_keys.add(source_key)
        else:
            self.state.copy_operations.append(item)

    def add_lineage(
        self,
        marker: dict[str, _Any],
        *,
        destination_prefix: str,
    ) -> None:
        """Validate and add one generated split-child lineage marker.

        Args:
            marker: Reviewed marker filename, text, and optional relation type.
            destination_prefix: Child destination prefix receiving the generated marker.

        Raises:
            ValueError: If the marker has an invalid filename or empty text.
            RuntimeError: If prior generated content conflicts at the same destination.
        """
        file_name = str(marker.get("file_name") or "").strip("/")
        content = str(marker.get("content") or "")
        if not file_name or "/" in file_name or not content:
            raise ValueError(f"invalid split lineage marker for {self.relative_path}")
        _record_generated_text_object(
            self.state.generated_objects,
            destination_key=f"{destination_prefix}{file_name}",
            content=content,
            relation_type=str(marker.get("relation_type") or "split"),
        )

    def finalize(self) -> None:
        """Record source deletion policy and the stable split summary entry.

        Raises:
            ValueError: If no child references a source object.
        """
        if not self.planned_source_keys:
            raise ValueError(f"split plan has no source objects: {self.relative_path}")
        planned_delete_keys = self.planned_source_keys - self.kept_source_keys
        self.state.source_delete_keys.update(planned_delete_keys)
        self.state.kept_source_keys.update(self.kept_source_keys)
        self.state.source_prefixes.append(
            {
                "source": self.relative_path,
                "destination": ",".join(
                    str(plan.get("block_id") or "").strip()
                    for plan in self.block_plans
                    if str(plan.get("block_id") or "").strip()
                ),
                "source_prefix": self.source_prefix,
                "destination_prefix": "",
                "operation": "object_split",
                "object_count": str(len(self.source_objects)),
                "planned_destination_count": str(self.planned_destinations),
                "planned_delete_count": str(len(planned_delete_keys)),
                "total_size": str(
                    sum(int(item.get("Size") or 0) for item in self.source_objects)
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


def _add_combination_marker_plan(
    row: dict[str, str],
    *,
    state: _SortedMismatchPlanningSession,
) -> None:
    """Add one reviewed reciprocal combination marker as a generated object.

    Args:
        row: Approved marker action, source path, and serialized marker evidence.
        state: Build session supplying the source root and generated-object accumulators.

    Raises:
        ValueError: If the approval, path, or marker payload is invalid.
        RuntimeError: If generated content conflicts at the same destination.
    """

    if str(row.get("review_action") or "") != "write_lineage_marker":
        raise ValueError("combination marker row is not approved for marker planning")
    relative_path = str(row.get("relative_set_path") or "").strip("/")
    if len(relative_path.split("/")) < 2:
        raise ValueError(f"invalid combination marker set path: {relative_path}")
    try:
        marker = _json.loads(str(row.get("marker_plan_json") or "{}"))
    except _json.JSONDecodeError as exc:
        raise ValueError("marker_plan_json is not valid JSON") from exc
    if not isinstance(marker, dict) or marker.get("relation_type") != "combination":
        raise ValueError("marker_plan_json is not a combination marker")
    if str(marker.get("relative_set_path") or "").strip("/") != relative_path:
        raise ValueError(f"combination marker path mismatch for {relative_path}")
    file_name = str(marker.get("file_name") or "").strip("/")
    content = str(marker.get("content") or "")
    if not file_name or "/" in file_name or not content:
        raise ValueError(f"invalid combination lineage marker for {relative_path}")
    destination_prefix = f"{state.root.prefix}/{relative_path}/"
    destination_key = f"{destination_prefix}{file_name}"
    _record_generated_text_object(
        state.generated_objects,
        destination_key=destination_key,
        content=content,
        relation_type="combination",
    )
    state.destination_prefixes.add(destination_prefix)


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
            _SplitPlanSession.from_row(row, state=state).plan()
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
