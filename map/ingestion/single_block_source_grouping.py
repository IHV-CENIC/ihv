"""Group loose single-block source media by source, capture day, and block."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
import re
from typing import Any

from map.ingestion.spatial_assignment_contract import (
    BlockAssignment as _BlockAssignment,
    block_assignment_payload as _block_assignment_payload,
)
from map.ingestion.spatial_capture_geometry import (
    build_capture_geometry,
    points_from_capture_geometry,
)
from map.ingestion.spatial_capture_boundary_policy import SINGLE_BLOCK_SOURCE_TOKENS
from map.ingestion.unsorted_intake_extracted_metadata import build_extracted_metadata
from map.ingestion.unsorted_intake_paths import set_id_for_path, sorting_destination_prefix


def group_single_block_source_sets(
    sets: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Merge ready loose-media records into one source/day/block set.

    I360, phone, iPhone, and glasses folders are intake containers rather than
    set boundaries.  Their files are first analyzed independently, then every
    ready record with the same normalized source, capture date, and field block
    is merged into one action/report identity.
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


def _group_key(record: Mapping[str, Any]) -> tuple[str, str, str] | None:
    extracted = _mapping(record.get("extracted_metadata"))
    candidate = _mapping(record.get("sorting_candidate"))
    source = str(extracted.get("source") or candidate.get("source") or "").lower()
    capture_date = str(extracted.get("capture_date") or candidate.get("capture_date") or "")
    block_id = str(candidate.get("block_id") or "")
    if source not in SINGLE_BLOCK_SOURCE_TOKENS or not capture_date or not block_id:
        return None
    if str(candidate.get("status") or "") != "ready":
        return None
    return (source, capture_date, block_id)


def _merge_group(
    records: Sequence[Mapping[str, Any]],
    *,
    source: str,
    capture_date: str,
    block_id: str,
) -> dict[str, Any]:
    members = sorted(records, key=lambda item: str(item.get("relative_set_path") or ""))
    first = members[0]
    set_name = f"{source}-{capture_date}-{_slug(block_id)}"
    relative_set_path = f"{_source_root(first, source)}/{capture_date}/{_slug(block_id)}"
    set_id = set_id_for_path(source, capture_date, set_name, relative_set_path)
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
    extracted = build_extracted_metadata(
        files,
        capture={"capture_date": capture_date, "source": "source_day_block_group"},
        source=source,
        set_name=set_name,
        spatial_assignment=spatial_assignment,
        split_candidate=None,
        capture_geometry=capture_geometry,
        set_id=set_id,
    )
    group_payload = {
        "action": "group_source_media_by_day_and_block",
        "group_id": set_id,
        "group_kind": "single_block_source_day",
        "grouped_for": "sorting_reports_moves_and_actions",
        "source": source,
        "block_id": block_id,
        "capture_date": capture_date,
        "relative_set_path": relative_set_path,
        "member_set_ids": [str(item.get("set_id") or "") for item in members],
        "member_relative_set_paths": [
            str(item.get("relative_set_path") or "") for item in members
        ],
    }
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
        set_name=set_name,
    )
    bucket = str(first.get("bucket") or "")
    candidate.update(
        {
            "status": "ready",
            "destination_prefix": destination_prefix,
            "destination_uri": f"s3://{bucket}/{destination_prefix}",
            "block_id": block_id,
            "capture_date": capture_date,
            "source": source,
            "set_name": set_name,
            "reasons": [],
        }
    )
    return {
        **deepcopy(dict(first)),
        "set_id": set_id,
        "set_prefix": _group_set_prefix(first, relative_set_path),
        "relative_set_path": relative_set_path,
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


def _merged_classification(
    records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
    *,
    source: str,
) -> dict[str, Any]:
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
    assignments = [
        _mapping(_mapping(item.get("extracted_metadata")).get("spatial_assignment"))
        for item in records
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in assignments)
    unmatched = sum(int(item.get("unmatched_point_count") or 0) for item in assignments)
    confidence = (
        "high"
        if all(item.get("assignment_confidence") == "high" for item in assignments)
        else "medium"
    )
    assignment = _BlockAssignment(
        block_id=block_id,
        route_boundary_id=None,
        suggested_block_id=block_id,
        assignment_confidence=confidence,
        assignment_method="single_block_source_day_group",
        point_count=point_count,
        block_counts={
            block_id: sum(
                int(_mapping(item.get("block_counts")).get(block_id) or 0)
                for item in assignments
            )
        },
        route_boundary_counts={},
        unmatched_point_count=unmatched,
        reasons=(),
    )
    return _block_assignment_payload(assignment) | {
        "member_assignment_count": len(assignments),
        "member_assignment_methods": sorted(
            {str(item.get("assignment_method") or "") for item in assignments}
        ),
    }


def _merged_capture_geometry(
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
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
    normalized = destination_prefix.strip("/")
    marker = "/BLOCKS/"
    if marker in normalized:
        return normalized.split(marker, 1)[0] + marker.rstrip("/")
    parts = normalized.split("/")
    return "/".join(parts[:-4]) or "IHV/SORTED/BLOCKS"


def _source_root(record: Mapping[str, Any], source: str) -> str:
    relative_path = str(record.get("relative_set_path") or "").strip("/")
    return relative_path.split("/", 1)[0] if relative_path else source


def _group_set_prefix(record: Mapping[str, Any], relative_set_path: str) -> str:
    prefix = str(record.get("set_prefix") or "").strip("/")
    original = str(record.get("relative_set_path") or "").strip("/")
    root = (
        prefix[: -len(original)].rstrip("/") if original and prefix.endswith(original) else ""
    )
    return "/".join(part for part in (root, relative_set_path) if part)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "unknown"


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


__all__ = ["group_single_block_source_sets"]
