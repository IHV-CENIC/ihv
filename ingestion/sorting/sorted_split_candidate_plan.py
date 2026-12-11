"""Build complete reviewed split plans from media and route evidence.

Own private file inventory, section assignment, safety-gate precedence and
lineage payloads. Shared filename ordering and lineage formats remain independent."""

from __future__ import annotations
from collections.abc import Mapping, Sequence
from typing import Any
from ingestion.contracts.set_lineage import split_lineage_marker
from common.io.json_helpers import mapping_or_empty as _mapping
from common.values.text_values import report_text as _text
from collections import Counter
from dataclasses import dataclass
from ingestion.contracts.filename_metadata import file_order_key as _filename_file_order_key
from common.values.numeric_values import nonnegative_int_or_none as _positive_int


def build_split_candidate_plan(
    set_record: Mapping[str, Any],
    split_candidate: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the action plan embedded in a split-candidate mismatch row.

    The plan maps each proposed destination block to the media objects that should be
    copied there and duplicates complete sidecars to every block. Unresolved media is never
    duplicated across children: the plan remains non-ready until every media object has one
    unambiguous route-section destination. Each child also receives a generated plaintext
    lineage marker so intentional sidecar duplication is distinguishable from a true copy.

    Args:
        set_record: Sorted-set record containing its relative path.
        split_candidate: Candidate blocks and section evidence.
        set_files: Sorted file records used to resolve media and sidecars.

    Returns:
        A ready split plan, an incomplete-metadata status, or an empty mapping for a
        non-candidate payload.
    """

    if not split_candidate.get("candidate"):
        return {}
    relative_set_path = _text(set_record.get("relative_set_path"))
    blocks = _split_blocks(split_candidate)
    if not relative_set_path or not blocks:
        return {"action": "split_block", "status": "missing_split_metadata"}
    sections = _split_sections(split_candidate)
    assignment = _assign_split_media(blocks, sections, set_files)
    combination_blocks = _combination_blocks(set_record, relative_set_path)
    verified_blocks = _verified_route_blocks(sections, combination_blocks)
    status = _split_plan_status(
        assignment,
        sections=sections,
        blocks=blocks,
        verified_blocks=verified_blocks,
    )
    return {
        "action": "split_block",
        "blocks": [
            {
                "block_id": block,
                "lineage_marker_files": [
                    split_lineage_marker(
                        relative_set_path,
                        destination_block=block,
                        sibling_blocks=blocks,
                    )
                ],
                "media_relative_paths": list(assignment.assigned_by_block[block]),
                "sidecar_relative_paths": list(assignment.sidecar_paths),
                "route_footprint_verified": block in verified_blocks,
            }
            for block in blocks
        ],
        "ambiguous_media_relative_paths": list(assignment.ambiguous_media_paths),
        "combination_verified_blocks": sorted(combination_blocks),
        "relative_set_path": relative_set_path,
        "shared_media_relative_paths": [],
        "status": status,
        "unassigned_media_relative_paths": list(assignment.unassigned_media_paths),
    }


def _split_plan_status(
    assignment: _SplitMediaAssignment,
    *,
    sections: Sequence[Mapping[str, Any]],
    blocks: Sequence[str],
    verified_blocks: set[str],
) -> str:
    """Return the first safety gate preventing an executable split plan.

    Args:
        assignment: Private media inventory and its unresolved, ambiguous, or empty
            destination evidence.
        sections: Route sections that can contribute assignment evidence.
        blocks: Requested destination block IDs.
        verified_blocks: Blocks with route-footprint or combination evidence.

    Returns:
        The highest-priority split-plan status.
    """

    if not assignment.media_paths:
        return "no_media_files"
    if not sections:
        return "needs_route_sections"
    if set(blocks).difference(verified_blocks):
        return "needs_route_footprint_or_combination"
    if assignment.ambiguous_media_paths:
        return "ambiguous_media_assignment"
    if assignment.unassigned_media_paths:
        return "unassigned_media_files"
    if assignment.empty_blocks:
        return "empty_split_block"
    return "ready"


def _combination_blocks(
    set_record: Mapping[str, Any],
    relative_set_path: str,
) -> set[str]:
    """Return partial route blocks completed by a time-adjacent set.

    Args:
        set_record: Sorted-set record containing extracted combination candidates.
        relative_set_path: Canonical path of the split-candidate set.

    Returns:
        Blocks with combination evidence involving the current set.
    """

    extracted = _mapping(set_record.get("extracted_metadata"))
    candidates = extracted.get("combination_candidates")
    if not isinstance(candidates, list):
        return set()
    blocks: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        members = {_text(value) for value in candidate.get("member_relative_set_paths") or []}
        block = _text(candidate.get("block_id"))
        if relative_set_path in members and block:
            blocks.add(block)
    return blocks


def _verified_route_blocks(
    sections: Sequence[Mapping[str, Any]],
    combination_blocks: set[str],
) -> set[str]:
    """Return blocks backed by contained section footprints or combo evidence.

    Args:
        sections: Prepared route sections also used for media assignment.
        combination_blocks: Blocks already verified by adjacent-set evidence.

    Returns:
        Blocks safe to include in a split plan.
    """

    verified = set(combination_blocks)
    sections_by_block: dict[str, list[Mapping[str, Any]]] = {}
    for section in sections:
        block = _text(section.get("block_id"))
        if block:
            sections_by_block.setdefault(block, []).append(section)
    for block, sections in sections_by_block.items():
        if len(sections) != 1:
            continue
        footprint = _mapping(sections[0].get("route_footprint"))
        if footprint.get("target_boundary_contained"):
            verified.add(block)
    return verified


def _split_blocks(split_candidate: Mapping[str, Any]) -> list[str]:
    """Return sorted destination block IDs for a split candidate payload.

    Args:
        split_candidate: Candidate payload containing raw block IDs.

    Returns:
        Unique, nonempty destination block IDs in stable order. Each ID is normalized once.
    """

    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, list):
        return []
    return sorted({text for block in blocks if (text := _text(block))})


def _split_sections(split_candidate: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return section mappings that can contribute media assignment evidence.

    Args:
        split_candidate: Candidate payload containing raw section values.

    Returns:
        Mapping-valued sections in retained source order.
    """

    sections = split_candidate.get("sections")
    if not isinstance(sections, list):
        return []
    return [section for section in sections if isinstance(section, Mapping)]


@dataclass(frozen=True)
class _SplitMediaAssignment:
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


def _assign_split_media(
    blocks: Sequence[str],
    sections: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> _SplitMediaAssignment:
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
    return _SplitMediaAssignment(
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


__all__ = ["build_split_candidate_plan"]
