"""Assign sorted media and sidecars to reviewed split-candidate blocks.

The route-safety plan owner decides whether an assignment is executable and builds lineage
markers. This module separately inventories report files, groups capture-point media, resolves
section paths and sidecar pairings, and reports incomplete or ambiguous assignments.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from map.ingestion.filename_metadata import file_order_key as _filename_file_order_key
from scripts.json_helpers import mapping_or_empty as _mapping
from scripts.numeric_values import nonnegative_int_or_none as _positive_int
from scripts.text_values import report_text as _text


@dataclass(frozen=True)
class SplitMediaAssignment:
    """Hold deterministic media assignment evidence for one split plan.

    Attributes:
        media_paths: Every unique media path in canonical path order.
        sidecar_paths: Every unique sidecar path duplicated to each child block.
        assigned_by_block: Sorted media paths assigned to each requested block.
        unassigned_media_paths: Media paths not covered by any section.
        ambiguous_media_paths: Media paths assigned to more than one block.
        empty_blocks: Requested blocks with no assigned media.
    """

    media_paths: tuple[str, ...]
    sidecar_paths: tuple[str, ...]
    assigned_by_block: dict[str, tuple[str, ...]]
    unassigned_media_paths: tuple[str, ...]
    ambiguous_media_paths: tuple[str, ...]
    empty_blocks: tuple[str, ...]


@dataclass(frozen=True)
class _SplitMediaInventory:
    """Index file identities and capture-point groups used for section resolution.

    Attributes:
        media_paths: Every unique media path in canonical path order.
        sidecar_paths: Every unique sidecar path in canonical path order.
        files_by_path: Last retained file record for each nonempty relative path.
        key_to_relative: Last retained relative path for each nonempty object key.
        media_groups: Canonically ordered media paths grouped by capture point.
    """

    media_paths: tuple[str, ...]
    sidecar_paths: tuple[str, ...]
    files_by_path: dict[str, Mapping[str, Any]]
    key_to_relative: dict[str, str]
    media_groups: tuple[tuple[str, ...], ...]


def assign_split_media(
    blocks: Sequence[str],
    sections: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> SplitMediaAssignment:
    """Resolve direct, paired-sidecar, and capture-index evidence into block media.

    Args:
        blocks: Requested destination block IDs in output order.
        sections: Split-candidate route sections containing block and media evidence.
        files: Sorted report file records containing paths, roles, keys, and metadata.

    Returns:
        Typed assignment evidence with sorted paths and explicit safety gaps.
        Destination counts identify both unassigned and ambiguously assigned media.
    """

    inventory = _index_split_files(files)
    assigned: dict[str, set[str]] = {block: set() for block in blocks}
    for section in sections:
        block = _text(section.get("block_id"))
        if block in assigned:
            assigned[block].update(_section_media_paths(section, inventory=inventory))

    destination_counts = Counter(path for paths in assigned.values() for path in paths)
    return SplitMediaAssignment(
        media_paths=inventory.media_paths,
        sidecar_paths=inventory.sidecar_paths,
        assigned_by_block={block: tuple(sorted(paths)) for block, paths in assigned.items()},
        unassigned_media_paths=tuple(
            path for path in inventory.media_paths if path not in destination_counts
        ),
        ambiguous_media_paths=tuple(
            sorted(path for path, count in destination_counts.items() if count > 1)
        ),
        empty_blocks=tuple(sorted(block for block, paths in assigned.items() if not paths)),
    )


def _index_split_files(files: Sequence[Mapping[str, Any]]) -> _SplitMediaInventory:
    """Build all file and capture-point indexes in one source traversal.

    Args:
        files: Sorted report file records in their retained source order.

    Returns:
        Immutable path collections plus direct lookup and ordered capture groups.
        Groups use their first file order key, with stable ties.
    """

    media_paths: set[str] = set()
    sidecar_paths: set[str] = set()
    files_by_path: dict[str, Mapping[str, Any]] = {}
    key_to_relative: dict[str, str] = {}
    grouped: dict[tuple[str, str], list[str]] = {}
    group_order: dict[tuple[str, str], tuple[str, str, int, str]] = {}

    for item in files:
        relative_path = _text(item.get("relative_path"))
        if relative_path:
            files_by_path[relative_path] = item
        key = _text(item.get("key"))
        if key and relative_path:
            key_to_relative[key] = relative_path
        role = _text(item.get("role"))
        if role == "sidecar" and relative_path:
            sidecar_paths.add(relative_path)
        if role != "media" or not relative_path:
            continue
        media_paths.add(relative_path)
        filename_metadata = _mapping(item.get("filename_metadata"))
        point_index = _positive_int(filename_metadata.get("point_index"))
        group_key = (
            ("point", str(point_index))
            if point_index is not None and point_index > 0
            else ("path", relative_path)
        )
        grouped.setdefault(group_key, []).append(relative_path)
        group_order.setdefault(group_key, _filename_file_order_key(item))

    ordered_groups = tuple(
        tuple(sorted(grouped[key])) for key in sorted(group_order, key=group_order.__getitem__)
    )
    return _SplitMediaInventory(
        media_paths=tuple(sorted(media_paths)),
        sidecar_paths=tuple(sorted(sidecar_paths)),
        files_by_path=files_by_path,
        key_to_relative=key_to_relative,
        media_groups=ordered_groups,
    )


def _section_media_paths(
    section: Mapping[str, Any],
    *,
    inventory: _SplitMediaInventory,
) -> set[str]:
    """Resolve one section's direct paths, sidecar pairings, and capture indexes.

    Args:
        section: Split section containing relative paths and optional index bounds.
        inventory: Pre-indexed report files and ordered capture-point groups.

    Returns:
        Media paths supported by any of the section's retained evidence.
    """

    paths: set[str] = set()
    relative_paths = section.get("relative_paths")
    if isinstance(relative_paths, list):
        for value in relative_paths:
            relative_path = _text(value)
            if not relative_path:
                continue
            item = inventory.files_by_path.get(relative_path, {})
            if _text(item.get("role")) == "media":
                paths.add(relative_path)
                continue
            paired_keys = item.get("paired_media_keys")
            if isinstance(paired_keys, list):
                paths.update(
                    paired_path
                    for key in paired_keys
                    if (paired_path := inventory.key_to_relative.get(_text(key), ""))
                )

    start = _positive_int(section.get("start_index"))
    end = _positive_int(section.get("end_index"))
    if start is not None and end is not None and end >= start:
        for group in inventory.media_groups[start : end + 1]:
            paths.update(group)
    return paths


__all__ = ["SplitMediaAssignment", "assign_split_media"]
