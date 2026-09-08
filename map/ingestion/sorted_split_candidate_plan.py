"""Build split-candidate action plans for sorted-media mismatch reports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.set_lineage import split_lineage_marker
from map.ingestion.sorted_split_media_assignment import (
    assign_split_media as _assign_split_media,
)
from scripts.json_helpers import mapping_or_empty as _mapping
from scripts.text_values import report_text as _text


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
    verified_blocks = _verified_route_blocks(split_candidate, combination_blocks)
    status = _split_plan_status(
        media_paths=assignment.media_paths,
        sections=sections,
        blocks=blocks,
        verified_blocks=verified_blocks,
        unassigned_media=assignment.unassigned_media_paths,
        ambiguous_media=assignment.ambiguous_media_paths,
        empty_blocks=assignment.empty_blocks,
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
    *,
    media_paths: Sequence[str],
    sections: Sequence[Mapping[str, Any]],
    blocks: Sequence[str],
    verified_blocks: set[str],
    unassigned_media: Sequence[str],
    ambiguous_media: Sequence[str],
    empty_blocks: Sequence[str],
) -> str:
    """Return the first safety gate preventing an executable split plan.

    Args:
        media_paths: All media paths available for assignment.
        sections: Route sections that can contribute assignment evidence.
        blocks: Requested destination block IDs.
        verified_blocks: Blocks with route-footprint or combination evidence.
        unassigned_media: Media paths not covered by any section.
        ambiguous_media: Media paths covered by more than one block.
        empty_blocks: Destination blocks with no assigned media.

    Returns:
        The highest-priority split-plan status.
    """

    if not media_paths:
        return "no_media_files"
    if not sections:
        return "needs_route_sections"
    if set(blocks).difference(verified_blocks):
        return "needs_route_footprint_or_combination"
    if ambiguous_media:
        return "ambiguous_media_assignment"
    if unassigned_media:
        return "unassigned_media_files"
    if empty_blocks:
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
    split_candidate: Mapping[str, Any],
    combination_blocks: set[str],
) -> set[str]:
    """Return blocks backed by contained section footprints or combo evidence.

    Args:
        split_candidate: Candidate payload containing route sections.
        combination_blocks: Blocks already verified by adjacent-set evidence.

    Returns:
        Blocks safe to include in a split plan.
    """

    verified = set(combination_blocks)
    sections_by_block: dict[str, list[Mapping[str, Any]]] = {}
    for section in _split_sections(split_candidate):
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


__all__ = ["build_split_candidate_plan"]
