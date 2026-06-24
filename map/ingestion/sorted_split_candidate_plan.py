"""Build split-candidate action plans for sorted-media mismatch reports."""

from __future__ import annotations

from typing import Any, Mapping


def build_split_candidate_plan(
    set_record: Mapping[str, Any],
    split_candidate: Mapping[str, Any],
    set_files: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the action plan embedded in a split-candidate mismatch row.

    The plan maps each proposed destination block to the media objects that should be
    copied there and duplicates sidecars to every block. When section evidence references
    sidecars or section indexes instead of media paths, the helper resolves those back to
    the paired or ordered media files.
    """

    if not split_candidate.get("candidate"):
        return {}
    relative_set_path = _text(set_record.get("relative_set_path"))
    blocks = _split_blocks(split_candidate)
    if not relative_set_path or not blocks:
        return {"action": "split_block", "status": "missing_split_metadata"}
    media_paths = _paths_for_role(set_files, "media")
    sidecar_paths = _paths_for_role(set_files, "sidecar")
    media_by_path = {path: item for path, item in _files_by_relative_path(set_files).items()}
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
            media_by_path=media_by_path,
            key_to_relative=key_to_relative,
        )
        section_media.update(_media_paths_for_section_indexes(section, media_groups))
        assigned_by_block[block].update(section_media)
    assigned_paths = set().union(*assigned_by_block.values()) if assigned_by_block else set()
    shared_media = sorted(path for path in media_paths if path not in assigned_paths)
    for block in blocks:
        assigned_by_block[block].update(shared_media)
    status = "ready" if media_paths else "no_media_files"
    return {
        "action": "split_block",
        "blocks": [
            {
                "block_id": block,
                "media_relative_paths": sorted(assigned_by_block[block]),
                "sidecar_relative_paths": sidecar_paths,
            }
            for block in blocks
        ],
        "relative_set_path": relative_set_path,
        "shared_media_relative_paths": shared_media,
        "status": status,
    }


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
    media_by_path: Mapping[str, Mapping[str, Any]],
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
        item = media_by_path.get(relative_path)
        if item is not None and _text(item.get("role")) == "media":
            paths.add(relative_path)
            continue
        sidecar = media_by_path.get(relative_path)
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
    """Group ordered media paths by capture point when metadata exposes point indexes."""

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
        group_order.setdefault(group_key, _file_order_key(item))
    return [
        sorted(grouped[key])
        for key, _order in sorted(group_order.items(), key=lambda item: item[1])
    ]


def _file_order_key(item: Mapping[str, Any]) -> tuple[str, str, int, str]:
    """Return a stable ordering key for media files in split sections."""

    filename_metadata = _mapping(item.get("filename_metadata"))
    point_index = _positive_int(filename_metadata.get("point_index"))
    return (
        _text(filename_metadata.get("date_token")),
        _text(filename_metadata.get("time_token")),
        point_index or 0,
        _text(item.get("relative_path") or item.get("key")),
    )


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return mapping values unchanged and non-mappings as empty dictionaries."""

    return value if isinstance(value, Mapping) else {}


def _positive_int(value: Any) -> int | None:
    """Return a non-negative integer parsed from a loose metadata value."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _text(value: Any) -> str:
    """Return a stripped text representation for report metadata values."""

    return str(value or "").strip()


__all__ = ["build_split_candidate_plan"]
