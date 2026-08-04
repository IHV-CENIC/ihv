"""Build split-candidate action plans for sorted-media mismatch reports."""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion.filename_metadata import file_order_key as _filename_file_order_key
from map.ingestion.set_lineage import split_lineage_marker
from map.ingestion.value_helpers import (
    mapping_or_empty as _mapping,
    nonnegative_int_or_none as _positive_int,
    report_text as _text,
)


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
    media_paths = _paths_for_role(set_files, "media")
    sidecar_paths = _paths_for_role(set_files, "sidecar")
    files_by_path = _files_by_relative_path(set_files)
    key_to_relative = {
        _text(item.get("key")): _text(item.get("relative_path"))
        for item in set_files
        if _text(item.get("key")) and _text(item.get("relative_path"))
    }
    media_groups = _ordered_media_groups(set_files)
    assigned_by_block: dict[str, set[str]] = {block: set() for block in blocks}
    for section in _split_sections(split_candidate):
        block = _text(section.get("block_id"))
        if block not in assigned_by_block:
            continue
        section_media = _section_media_paths(
            section,
            files_by_path=files_by_path,
            key_to_relative=key_to_relative,
        )
        section_media.update(_media_paths_for_section_indexes(section, media_groups))
        assigned_by_block[block].update(section_media)
    assigned_paths = set().union(*assigned_by_block.values()) if assigned_by_block else set()
    unassigned_media = sorted(path for path in media_paths if path not in assigned_paths)
    path_destinations: dict[str, list[str]] = {}
    for block, paths in assigned_by_block.items():
        for path in paths:
            path_destinations.setdefault(path, []).append(block)
    ambiguous_media = sorted(
        path for path, destinations in path_destinations.items() if len(destinations) > 1
    )
    empty_blocks = sorted(block for block, paths in assigned_by_block.items() if not paths)
    combination_blocks = _combination_blocks(set_record, relative_set_path)
    verified_blocks = _verified_route_blocks(split_candidate, combination_blocks)
    status = _split_plan_status(
        media_paths=media_paths,
        sections=_split_sections(split_candidate),
        blocks=blocks,
        verified_blocks=verified_blocks,
        unassigned_media=unassigned_media,
        ambiguous_media=ambiguous_media,
        empty_blocks=empty_blocks,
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
                "media_relative_paths": sorted(assigned_by_block[block]),
                "sidecar_relative_paths": sidecar_paths,
                "route_footprint_verified": block in verified_blocks,
            }
            for block in blocks
        ],
        "ambiguous_media_relative_paths": ambiguous_media,
        "combination_verified_blocks": sorted(combination_blocks),
        "relative_set_path": relative_set_path,
        "shared_media_relative_paths": [],
        "status": status,
        "unassigned_media_relative_paths": unassigned_media,
    }


def _split_plan_status(
    *,
    media_paths: list[str],
    sections: list[Mapping[str, Any]],
    blocks: list[str],
    verified_blocks: set[str],
    unassigned_media: list[str],
    ambiguous_media: list[str],
    empty_blocks: list[str],
) -> str:
    """Return the first safety gate preventing an executable split plan."""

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
    """Return partial route blocks completed by a time-adjacent set."""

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
    """Return blocks backed by contained section footprints or combo evidence."""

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
    """Return sorted destination block IDs for a split candidate payload."""

    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, list):
        return []
    return sorted({_text(block) for block in blocks if _text(block)})


def _split_sections(split_candidate: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return section mappings that can contribute media assignment evidence."""

    sections = split_candidate.get("sections")
    if not isinstance(sections, list):
        return []
    return [section for section in sections if isinstance(section, Mapping)]


def _paths_for_role(files: list[Mapping[str, Any]], role: str) -> list[str]:
    """Return sorted relative file paths for one metadata role."""

    return sorted(
        {
            _text(item.get("relative_path"))
            for item in files
            if _text(item.get("role")) == role and _text(item.get("relative_path"))
        }
    )


def _files_by_relative_path(
    files: list[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    """Index file records by relative path, omitting incomplete rows."""

    return {
        _text(item.get("relative_path")): item
        for item in files
        if _text(item.get("relative_path"))
    }


def _section_media_paths(
    section: Mapping[str, Any],
    *,
    files_by_path: Mapping[str, Mapping[str, Any]],
    key_to_relative: Mapping[str, str],
) -> set[str]:
    """Resolve media paths directly referenced by a split-candidate section."""

    paths: set[str] = set()
    relative_paths = section.get("relative_paths")
    if not isinstance(relative_paths, list):
        return paths
    for value in relative_paths:
        relative_path = _text(value)
        if not relative_path:
            continue
        item = files_by_path.get(relative_path)
        if item is not None and _text(item.get("role")) == "media":
            paths.add(relative_path)
            continue
        sidecar = files_by_path.get(relative_path)
        if sidecar is None:
            sidecar = {}
        paired_keys = sidecar.get("paired_media_keys")
        if isinstance(paired_keys, list):
            paths.update(
                key_to_relative.get(_text(key), "")
                for key in paired_keys
                if key_to_relative.get(_text(key), "")
            )
    return paths


def _media_paths_for_section_indexes(
    section: Mapping[str, Any],
    media_groups: list[list[str]],
) -> set[str]:
    """Return ordered media groups covered by section start/end indexes."""

    start = _positive_int(section.get("start_index"))
    end = _positive_int(section.get("end_index"))
    if start is None or end is None or end < start:
        return set()
    paths: set[str] = set()
    for group in media_groups[start : end + 1]:
        paths.update(group)
    return paths


def _ordered_media_groups(files: list[Mapping[str, Any]]) -> list[list[str]]:
    """Group ordered media paths by capture point when metadata exposes point indexes.

    Args:
        files: Sorted report files containing roles, paths, and filename metadata.

    Returns:
        Media paths grouped by point index and ordered by the canonical filename key.
    """

    grouped: dict[tuple[str, str], list[str]] = {}
    group_order: dict[tuple[str, str], tuple[str, str, int, str]] = {}
    for item in files:
        if _text(item.get("role")) != "media":
            continue
        relative_path = _text(item.get("relative_path"))
        if not relative_path:
            continue
        filename_metadata = _mapping(item.get("filename_metadata"))
        point_index = _positive_int(filename_metadata.get("point_index"))
        if point_index and point_index > 0:
            group_key = ("point", str(point_index))
        else:
            group_key = ("path", relative_path)
        grouped.setdefault(group_key, []).append(relative_path)
        group_order.setdefault(group_key, _filename_file_order_key(item))
    return [
        sorted(grouped[key])
        for key, _order in sorted(group_order.items(), key=lambda item: item[1])
    ]


__all__ = ["build_split_candidate_plan"]
