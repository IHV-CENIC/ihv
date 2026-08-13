"""Annotate time-adjacent set combination and mixed split candidates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
import re
from typing import Any

from map.ingestion.filename_metadata import filename_metadata_timestamp
from map.ingestion.set_lineage import combination_lineage_markers
from map.ingestion.spatial_capture_boundary_policy import SINGLE_BLOCK_SOURCE_TOKENS

_PATH_TIMESTAMP_RE = re.compile(r"(?P<date>20\d{6})[_-]?(?P<time>\d{6})")


def annotate_spatial_set_relations(
    sets: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Add combination and composable split evidence to report set records.

    Only immediate time neighbors from the same source and capture day are compared. Covered
    boundary-sample indexes originate in the per-set containment analysis, so their union can
    prove that two partial footprints jointly cover a complete field boundary.

    Args:
        sets: Sorted-set records containing capture and spatial-boundary evidence.

    Returns:
        Deep-copied records with cross-set candidates attached in relative-path order.
    """

    records = [deepcopy(dict(item)) for item in sets]
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        source, capture_date = _source_and_date(record)
        if not source or not capture_date or source in SINGLE_BLOCK_SOURCE_TOKENS:
            continue
        groups.setdefault((source, capture_date), []).append(record)
    for members in groups.values():
        ordered = sorted(members, key=_capture_order_key)
        for first, second in zip(ordered, ordered[1:]):
            _annotate_pair(first, second)
    return sorted(records, key=lambda item: str(item.get("relative_set_path") or ""))


def _annotate_pair(first: dict[str, Any], second: dict[str, Any]) -> None:
    """Attach shared combination evidence when adjacent sets complete one field boundary.

    Args:
        first: Earlier mutable set record in capture order.
        second: Later mutable set record in capture order.
    """

    first_matches = _boundary_matches(first)
    second_matches = _boundary_matches(second)
    for block_id in sorted(set(first_matches).intersection(second_matches)):
        first_match = first_matches[block_id]
        second_match = second_matches[block_id]
        if first_match.get("boundary_kind") != "field_block":
            continue
        if first_match.get("contained") or second_match.get("contained"):
            continue
        sample_count = int(first_match.get("sample_count") or 0)
        if sample_count <= 0 or sample_count != int(second_match.get("sample_count") or 0):
            continue
        first_indexes = _covered_indexes(first_match)
        second_indexes = _covered_indexes(second_match)
        if not first_indexes or not second_indexes:
            continue
        if len(first_indexes.union(second_indexes)) != sample_count:
            continue
        candidate = {
            "action": "combine_time_adjacent_sets",
            "candidate": True,
            "block_id": block_id,
            "combined_coverage_percent": 100.0,
            "member_set_ids": [_set_identity(first), _set_identity(second)],
            "member_relative_set_paths": [
                str(first.get("relative_set_path") or ""),
                str(second.get("relative_set_path") or ""),
            ],
            "contributions": [
                _contribution(first, first_match),
                _contribution(second, second_match),
            ],
        }
        candidate["lineage_marker_plans"] = combination_lineage_markers(
            candidate["member_relative_set_paths"],
            block_id=block_id,
        )
        _append_candidate(first, "combination_candidates", candidate)
        _append_candidate(second, "combination_candidates", candidate)
        _annotate_mixed_outcome(first, combination_block=block_id)
        _annotate_mixed_outcome(second, combination_block=block_id)


def _annotate_mixed_outcome(record: dict[str, Any], *, combination_block: str) -> None:
    """Attach split evidence when a combination member also covers other field blocks.

    Args:
        record: Mutable set record receiving relation evidence.
        combination_block: Field block completed with the adjacent set.
    """

    contained_blocks = set(_contained_field_blocks(record))
    extracted = dict(_mapping(record.get("extracted_metadata")))
    existing_split = _mapping(extracted.get("split_candidate"))
    route_blocks = {
        str(value) for value in existing_split.get("blocks") or [] if str(value).strip()
    }
    split_blocks = sorted(contained_blocks.union(route_blocks).difference({combination_block}))
    if not split_blocks:
        return
    candidate = {
        "action": "combine_and_split",
        "candidate": True,
        "combination_block_id": combination_block,
        "split_block_ids": split_blocks,
        "message": (
            f"part of this set combines with the adjacent {combination_block} set; "
            f"remaining coverage is a split candidate for {', '.join(split_blocks)}"
        ),
    }
    _append_candidate(record, "mixed_combination_split_candidates", candidate)
    extracted = dict(_mapping(record.get("extracted_metadata")))
    split = dict(_mapping(extracted.get("split_candidate")))
    split.update(
        {
            "action": "split_block",
            "candidate": True,
            "blocks": sorted(
                set(str(value) for value in split.get("blocks") or [])
                | {combination_block, *split_blocks}
            ),
            "combination_block_id": combination_block,
            "mixed_combination_split": True,
            "message": candidate["message"],
        }
    )
    split.setdefault("sections", [])
    split.setdefault("section_count", len(split.get("sections") or []))
    extracted["split_candidate"] = split
    record["extracted_metadata"] = extracted
    sorting_candidate = record.get("sorting_candidate")
    if isinstance(sorting_candidate, Mapping):
        sorting = dict(sorting_candidate)
        sorting["status"] = "needs_review"
        reasons = [str(value) for value in sorting.get("reasons") or []]
        if candidate["message"] not in reasons:
            reasons.append(candidate["message"])
        sorting["reasons"] = reasons
        record["sorting_candidate"] = sorting


def _append_candidate(record: dict[str, Any], key: str, candidate: Mapping[str, Any]) -> None:
    """Append one unique relation candidate to a record's extracted metadata.

    Args:
        record: Mutable set record receiving the candidate.
        key: Extracted-metadata collection that owns the candidate.
        candidate: Combination or mixed split candidate to copy into the collection.
    """

    extracted = dict(_mapping(record.get("extracted_metadata")))
    candidates = [dict(item) for item in extracted.get(key) or [] if isinstance(item, Mapping)]
    identity = (
        str(candidate.get("block_id") or candidate.get("combination_block_id") or ""),
        tuple(str(value) for value in candidate.get("member_set_ids") or []),
    )
    if all(
        (
            str(item.get("block_id") or item.get("combination_block_id") or ""),
            tuple(str(value) for value in item.get("member_set_ids") or []),
        )
        != identity
        for item in candidates
    ):
        candidates.append(dict(candidate))
    extracted[key] = candidates
    record["extracted_metadata"] = extracted


def _boundary_matches(record: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Index one set's nonblank spatial-boundary matches by block ID.

    Args:
        record: Set record containing optional spatial assignment evidence.

    Returns:
        Boundary-match mappings keyed by their normalized string block ID.
    """

    spatial = _mapping(_mapping(record.get("extracted_metadata")).get("spatial_assignment"))
    fit = _mapping(spatial.get("boundary_fit"))
    return {
        str(item.get("block_id") or ""): item
        for item in fit.get("boundaries") or []
        if isinstance(item, Mapping) and str(item.get("block_id") or "")
    }


def _contained_field_blocks(record: Mapping[str, Any]) -> list[str]:
    """Return field-block IDs fully contained by one set's capture footprint.

    Args:
        record: Set record containing optional spatial assignment evidence.

    Returns:
        Contained block IDs in the stored evidence order.
    """

    spatial = _mapping(_mapping(record.get("extracted_metadata")).get("spatial_assignment"))
    fit = _mapping(spatial.get("boundary_fit"))
    return [str(value) for value in fit.get("contained_field_blocks") or []]


def _contribution(
    record: Mapping[str, Any],
    boundary_match: Mapping[str, Any],
) -> dict[str, Any]:
    """Project one set's contribution to a combined field-boundary match.

    Args:
        record: Set record contributing partial coverage.
        boundary_match: Spatial boundary evidence for the shared field block.

    Returns:
        Stable set identity, path, coverage, and covered-sample count.
    """

    return {
        "set_id": _set_identity(record),
        "relative_set_path": str(record.get("relative_set_path") or ""),
        "coverage_percent": float(boundary_match.get("coverage_percent") or 0.0),
        "covered_sample_count": int(boundary_match.get("covered_sample_count") or 0),
    }


def _covered_indexes(match: Mapping[str, Any]) -> set[int]:
    """Return the integer boundary-sample indexes covered by one match.

    Args:
        match: Spatial boundary match containing serialized sample indexes.

    Returns:
        Unique covered sample indexes.
    """

    return {int(value) for value in match.get("covered_sample_indexes") or []}


def _source_and_date(record: Mapping[str, Any]) -> tuple[str, str]:
    """Resolve one set's normalized source and capture date across report projections.

    Args:
        record: Set record containing extracted, path, or sorting-candidate metadata.

    Returns:
        Lowercase source and capture-date text, with blanks for missing values.
    """

    extracted = _mapping(record.get("extracted_metadata"))
    path = _mapping(record.get("path_metadata"))
    candidate = _mapping(record.get("sorting_candidate"))
    source = str(
        extracted.get("source") or path.get("source") or candidate.get("source") or ""
    )
    capture_date = str(
        extracted.get("capture_date")
        or path.get("capture_date")
        or candidate.get("capture_date")
        or ""
    )
    return source.lower(), capture_date


def _capture_order_key(record: Mapping[str, Any]) -> tuple[str, str]:
    """Return the earliest available capture identity used to order adjacent sets.

    Args:
        record: Set record containing file timestamps, a timestamped path, or modification
            time.

    Returns:
        Capture timestamp and relative path for deterministic ordering.
    """

    timestamps = sorted(
        timestamp
        for item in record.get("files") or []
        if isinstance(item, Mapping)
        for timestamp in [filename_metadata_timestamp(item.get("filename_metadata"))]
        if "T" in timestamp
    )
    if timestamps:
        return timestamps[0], str(record.get("relative_set_path") or "")
    path = str(record.get("relative_set_path") or "")
    match = _PATH_TIMESTAMP_RE.search(path)
    if match:
        date_token, time_token = match.group("date"), match.group("time")
        return (
            f"{date_token[:4]}-{date_token[4:6]}-{date_token[6:8]}T"
            f"{time_token[:2]}:{time_token[2:4]}:{time_token[4:6]}",
            path,
        )
    return str(record.get("latest_modified") or ""), path


def _set_identity(record: Mapping[str, Any]) -> str:
    """Return the stable set ID, falling back to its relative path.

    Args:
        record: Set record containing an optional stable identifier.

    Returns:
        Set identity text or an empty string when neither field is available.
    """

    return str(record.get("set_id") or record.get("relative_set_path") or "")


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return a mapping value or an immutable empty mapping view.

    Args:
        value: Candidate mapping value.

    Returns:
        The supplied mapping or an empty mapping for other value types.
    """

    return value if isinstance(value, Mapping) else {}


__all__ = ["annotate_spatial_set_relations"]
