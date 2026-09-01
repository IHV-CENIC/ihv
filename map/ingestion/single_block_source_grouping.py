"""Project single-block source groups into unsorted and sorted report records.

Shared eligibility, identity, lineage, and assignment policy lives in
:mod:`map.ingestion.single_block_source_grouping_policy`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from map.ingestion.gps_metadata_summary import gps_evidence as _gps_evidence
from map.ingestion.single_block_source_grouping_policy import (
    build_sorted_single_block_source_group as _build_sorted_group_identity,
    build_unsorted_single_block_source_group as _build_unsorted_group_identity,
    merge_single_block_assignments as _merge_assignments,
    single_block_group_key as _single_block_group_key,
)
from map.ingestion.spatial_capture_geometry import (
    build_capture_geometry,
    points_from_capture_geometry,
)
from map.ingestion.unsorted_intake_extracted_metadata import build_extracted_metadata
from map.ingestion.unsorted_intake_paths import (
    sorting_destination_prefix,
)
from map.ingestion.value_helpers import mapping_or_empty as _mapping
from scripts.s3_uri import s3_uri as _s3_uri


def group_single_block_source_sets(
    sets: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Merge ready loose-media records into one source/day/block set.

    A7CR, I360, phone, iPhone, and glasses folders are intake containers rather
    than set boundaries. Their capture stems are first analyzed independently,
    then every ready record with the same normalized source, capture date, and
    field block is merged into one action/report identity.
    """

    records = [deepcopy(dict(item)) for item in sets]
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    ineligible: list[dict[str, Any]] = []
    for record in records:
        key = _group_key(record)
        if key is None:
            ineligible.append(record)
        else:
            grouped.setdefault(key, []).append(record)
    merged = [
        _merge_group(members, source=key[0], capture_date=key[1], block_id=key[2])
        if len(members) > 1
        else members[0]
        for key, members in sorted(grouped.items())
    ]
    return sorted(
        [*ineligible, *merged],
        key=lambda item: str(item.get("relative_set_path") or ""),
    )


def group_sorted_single_block_source_sets(
    set_records: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, dict[str, Any]]]]:
    """Merge ready sorted rows into one normalized source/day/block record.

    Args:
        set_records: Sorted validation records in report traversal order.

    Returns:
        Grouped validation records plus original-to-grouped parent-path replacements.
    """

    records = [deepcopy(dict(item)) for item in set_records]
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    passthrough: list[dict[str, Any]] = []
    for record in records:
        key = _sorted_group_key(record)
        if key is None:
            passthrough.append(record)
        else:
            groups.setdefault(key, []).append(record)
    grouped_paths: dict[str, tuple[str, dict[str, Any]]] = {}
    grouped: list[dict[str, Any]] = []
    for key, members in sorted(groups.items()):
        if len(members) == 1:
            grouped.append(members[0])
            continue
        merged = _merge_sorted_group(
            members,
            source=key[0],
            capture_date=key[1],
            block_id=key[2],
        )
        path_metadata = dict(merged["path_metadata"])
        for member in members:
            grouped_paths[str(member.get("relative_set_path") or "")] = (
                str(merged["relative_set_path"]),
                path_metadata,
            )
        grouped.append(merged)
    return (
        sorted(
            [*passthrough, *grouped],
            key=lambda item: str(item.get("relative_set_path") or ""),
        ),
        grouped_paths,
    )


def replace_grouped_file_parents(
    files: Sequence[Mapping[str, Any]],
    grouped_paths: Mapping[str, tuple[str, Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Point files at the normalized daily set that owns their validation.

    Args:
        files: Sorted file records whose parent paths may reference original sets.
        grouped_paths: Original parent paths mapped to grouped paths and path metadata.

    Returns:
        File-record copies with grouped parents where a replacement exists.
    """

    replaced: list[dict[str, Any]] = []
    for file_record in files:
        record = dict(file_record)
        grouped = grouped_paths.get(str(record.get("relative_parent") or ""))
        if grouped:
            record["relative_parent"] = grouped[0]
            record["path_metadata"] = dict(grouped[1])
        replaced.append(record)
    return replaced


def _group_key(record: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """Return the canonical group key for one ready unsorted record."""

    extracted = _mapping(record.get("extracted_metadata"))
    candidate = _mapping(record.get("sorting_candidate"))
    return _single_block_group_key(
        source=extracted.get("source") or candidate.get("source"),
        capture_date=extracted.get("capture_date") or candidate.get("capture_date"),
        block_id=candidate.get("block_id"),
        status=candidate.get("status"),
    )


def _sorted_group_key(record: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """Return the canonical group key for one ready sorted validation record."""

    path = _mapping(record.get("path_metadata"))
    spatial = _mapping(_mapping(record.get("extracted_metadata")).get("spatial_assignment"))
    return _single_block_group_key(
        source=path.get("source"),
        capture_date=path.get("capture_date"),
        block_id=path.get("block_id"),
        status=record.get("status"),
        assigned_block_id=spatial.get("block_id"),
    )


def _merge_group(
    records: Sequence[Mapping[str, Any]],
    *,
    source: str,
    capture_date: str,
    block_id: str,
) -> dict[str, Any]:
    """Merge compatible unsorted records into one report and action identity."""

    members = sorted(records, key=lambda item: str(item.get("relative_set_path") or ""))
    first = members[0]
    group = _build_unsorted_group_identity(
        source=source,
        capture_date=capture_date,
        block_id=block_id,
        source_root=_source_root(first, source),
    )
    files = sorted(
        (
            deepcopy(dict(file_record))
            for member in members
            for file_record in member.get("files") or []
            if isinstance(file_record, Mapping)
        ),
        key=lambda item: str(item.get("key") or ""),
    )
    classification = _merged_classification(members, files, source=source)
    spatial_assignment = _merged_spatial_assignment(members, block_id=block_id)
    capture_geometry = _merged_capture_geometry(members)
    sidecar_gps = _gps_evidence(files, source="sidecar")
    embedded_gps = _gps_evidence(files, source="embedded")
    extracted = build_extracted_metadata(
        files,
        capture={"capture_date": capture_date, "source": "source_day_block_group"},
        source=source,
        set_name=group.set_name,
        spatial_assignment=spatial_assignment,
        split_candidate=None,
        capture_geometry=capture_geometry,
        set_id=group.group_id,
        sidecar_gps=sidecar_gps,
        embedded_gps=embedded_gps,
    )
    group_payload = group.lineage_payload(
        [str(item.get("relative_set_path") or "") for item in members],
        member_set_ids=[str(item.get("set_id") or "") for item in members],
    )
    extracted["source_day_block_group"] = group_payload
    if source == "i360":
        extracted["i360_action_group"] = group_payload

    candidate = dict(_mapping(first.get("sorting_candidate")))
    sorted_prefix = _sorted_root(str(candidate.get("destination_prefix") or ""))
    destination_prefix = sorting_destination_prefix(
        sorted_prefix,
        block_id=block_id,
        capture_date=capture_date,
        source=source,
        set_name=group.set_name,
    )
    bucket = str(first.get("bucket") or "")
    candidate.update(
        {
            "status": "ready",
            "destination_prefix": destination_prefix,
            "destination_uri": _s3_uri(bucket, destination_prefix),
            "block_id": block_id,
            "capture_date": capture_date,
            "source": source,
            "set_name": group.set_name,
            "reasons": [],
        }
    )
    return {
        **deepcopy(dict(first)),
        "set_id": group.group_id,
        "set_prefix": _group_set_prefix(first, group.relative_set_path),
        "relative_set_path": group.relative_set_path,
        "object_count": len(files),
        "total_size": sum(int(item.get("size") or 0) for item in files),
        "latest_modified": max(
            (str(item.get("latest_modified") or "") for item in members),
            default="",
        )
        or None,
        "sample_keys": [str(item.get("key") or "") for item in files[:25]],
        "classification": classification,
        "extracted_metadata": extracted,
        "sorting_candidate": candidate,
        "files": files,
    }


def _merge_sorted_group(
    records: Sequence[Mapping[str, Any]],
    *,
    source: str,
    capture_date: str,
    block_id: str,
) -> dict[str, Any]:
    """Merge compatible sorted records into one validation and action identity."""

    members = sorted(records, key=lambda item: str(item.get("relative_set_path") or ""))
    first = deepcopy(dict(members[0]))
    group = _build_sorted_group_identity(
        source=source,
        capture_date=capture_date,
        block_id=block_id,
    )
    path_metadata = dict(_mapping(first.get("path_metadata")))
    path_metadata.update(
        {
            "block_id": block_id,
            "capture_date": capture_date,
            "source": source,
            "set_name": group.set_name,
            "review_notes": [],
        }
    )
    extracted = dict(_mapping(first.get("extracted_metadata")))
    group_payload = group.lineage_payload(
        [str(member.get("relative_set_path") or "") for member in members]
    )
    extracted["source_day_block_group"] = group_payload
    if source == "i360":
        extracted["i360_action_group"] = group_payload
    extracted["spatial_assignment"] = _merge_assignments(
        _member_assignments(members),
        block_id=block_id,
    )
    first.update(
        {
            "relative_set_path": group.relative_set_path,
            "set_prefix": _sorted_group_set_prefix(
                str(first.get("set_prefix") or ""),
                group.relative_set_path,
            ),
            "status": "ready",
            "file_count": sum(int(item.get("file_count") or 0) for item in members),
            "total_size": sum(int(item.get("total_size") or 0) for item in members),
            "by_role": dict(
                sorted(
                    sum(
                        (Counter(_mapping(item.get("by_role"))) for item in members),
                        Counter(),
                    ).items()
                )
            ),
            "path_metadata": path_metadata,
            "extracted_metadata": extracted,
            "findings": [],
        }
    )
    return first


def _merged_classification(
    records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
    *,
    source: str,
) -> dict[str, Any]:
    """Merge member media kinds, confidence, and classification reasons."""

    classifications = [_mapping(item.get("classification")) for item in records]
    kinds = {str(item.get("media_kind") or "") for item in files}
    if source == "i360":
        asset_class, modality = "i360_row_video", "i360"
    elif "video" in kinds:
        asset_class = "drone_rgb_video"
        modality = "mixed" if kinds.intersection({"image", "raster"}) else "video"
    else:
        asset_class, modality = "drone_rgb_image", "rgb"
    confidence_rank = {"high": 0, "medium": 1, "needs_review": 2}
    confidence = max(
        (str(item.get("confidence") or "needs_review") for item in classifications),
        key=lambda value: confidence_rank.get(value, 3),
        default="needs_review",
    )
    reasons = list(
        dict.fromkeys(
            str(reason)
            for item in classifications
            for reason in item.get("reasons") or []
            if str(reason).strip()
        )
    )
    return {
        "asset_class": asset_class,
        "modality": modality,
        "confidence": confidence,
        "reasons": reasons,
    }


def _merged_spatial_assignment(
    records: Sequence[Mapping[str, Any]],
    *,
    block_id: str,
) -> dict[str, object]:
    """Merge member assignment evidence and retain its method inventory."""

    assignments = _member_assignments(records)
    return _merge_assignments(assignments, block_id=block_id) | {
        "member_assignment_methods": sorted(
            {str(item.get("assignment_method") or "") for item in assignments}
        ),
    }


def _member_assignments(
    records: Sequence[Mapping[str, Any]],
) -> list[Mapping[str, Any]]:
    """Return normalized spatial-assignment payloads for grouped members."""

    return [
        _mapping(_mapping(item.get("extracted_metadata")).get("spatial_assignment"))
        for item in records
    ]


def _merged_capture_geometry(
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    """Combine member capture points into one grouped path and footprint."""

    points = [
        point
        for item in records
        for point in points_from_capture_geometry(
            _mapping(_mapping(item.get("extracted_metadata")).get("capture_geometry"))
        )
    ]
    geometry = build_capture_geometry([], points)
    if geometry is not None:
        geometry["geometry_source"] = "grouped_member_gps"
    return geometry


def _sorted_root(destination_prefix: str) -> str:
    """Recover the canonical sorted BLOCKS root from a candidate destination."""

    normalized = destination_prefix.strip("/")
    marker = "/BLOCKS/"
    if marker in normalized:
        return normalized.split(marker, 1)[0] + marker.rstrip("/")
    parts = normalized.split("/")
    return "/".join(parts[:-4]) or "IHV/SORTED/BLOCKS"


def _source_root(record: Mapping[str, Any], source: str) -> str:
    """Return the unsorted source container retained in a grouped relative path."""

    relative_path = str(record.get("relative_set_path") or "").strip("/")
    return relative_path.split("/", 1)[0] if relative_path else source


def _group_set_prefix(record: Mapping[str, Any], relative_set_path: str) -> str:
    """Replace the original relative path while retaining its source prefix."""

    prefix = str(record.get("set_prefix") or "").strip("/")
    original = str(record.get("relative_set_path") or "").strip("/")
    root = (
        prefix[: -len(original)].rstrip("/") if original and prefix.endswith(original) else ""
    )
    return "/".join(part for part in (root, relative_set_path) if part)


def _sorted_group_set_prefix(set_prefix: str, relative_set_path: str) -> str:
    """Replace the canonical BLOCKS-relative portion of a sorted set prefix."""

    marker = "/BLOCKS/"
    if marker in set_prefix:
        return set_prefix.split(marker, 1)[0] + marker + relative_set_path
    return relative_set_path


__all__ = [
    "group_single_block_source_sets",
    "group_sorted_single_block_source_sets",
    "replace_grouped_file_parents",
]
