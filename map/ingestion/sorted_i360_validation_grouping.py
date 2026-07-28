"""Group adjacent sorted I360 validation records into one actionable report set.

Sorted metadata reports carry validation rows and file records rather than unsorted-intake
action sets. This owner preserves that report-specific contract while keeping timestamp
adjacency, membership evidence, and file-parent rewrites out of generic report-envelope
assembly.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import datetime
import re
from typing import Any

from map.ingestion.unsorted_intake_paths import set_id_for_path as _set_id_for_path


_I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)
I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60


def group_sorted_i360_validation_sets(
    set_records: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, dict[str, Any]]]]:
    """Merge ready, adjacent, same-block I360 validation rows by capture time.

    Args:
        set_records: Sorted metadata validation rows before report-level finding suppression.

    Returns:
        Merged validation rows in stable path order and a mapping from original paths to their
        grouped path and canonical path metadata.
    """

    records = [deepcopy(dict(record)) for record in set_records]
    members = [
        member for record in records if (member := _i360_validation_member(record)) is not None
    ]
    merged_by_record_id: dict[int, dict[str, Any]] = {}
    grouped_paths: dict[str, tuple[str, dict[str, Any]]] = {}
    for cluster in _i360_validation_clusters(members):
        if len(cluster) < 2:
            continue
        merged = _merge_i360_validation_cluster(cluster)
        path_metadata = dict(merged["path_metadata"])
        for member in cluster:
            original_path = str(member["record"].get("relative_set_path") or "")
            grouped_paths[original_path] = (str(merged["relative_set_path"]), path_metadata)
            merged_by_record_id[id(member["record"])] = merged

    result: list[dict[str, Any]] = []
    emitted_merged_ids: set[int] = set()
    for record in records:
        merged = merged_by_record_id.get(id(record))
        if merged is None:
            result.append(record)
        elif id(merged) not in emitted_merged_ids:
            result.append(merged)
            emitted_merged_ids.add(id(merged))
    return (
        sorted(result, key=lambda item: str(item.get("relative_set_path") or "")),
        grouped_paths,
    )


def replace_grouped_i360_file_parents(
    files: Sequence[Mapping[str, Any]],
    grouped_paths: Mapping[str, tuple[str, Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Point I360 file records at the merged validation path that owns their set evidence.

    Args:
        files: Deduplicated sorted metadata file records.
        grouped_paths: Original-path mapping returned by ``group_sorted_i360_validation_sets``.

    Returns:
        File records with grouped parents and canonical path metadata where applicable.
    """

    replaced: list[dict[str, Any]] = []
    for file_record in files:
        record = dict(file_record)
        grouped = grouped_paths.get(_text(record.get("relative_parent")))
        if grouped:
            relative_parent, path_metadata = grouped
            record["relative_parent"] = relative_parent
            record["path_metadata"] = dict(path_metadata)
        replaced.append(record)
    return replaced


def _i360_validation_member(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return normalized clustering evidence for one ready sorted-I360 validation row.

    Args:
        record: Sorted metadata validation row to inspect.

    Returns:
        Record, path, spatial, and timestamp evidence, or ``None`` when the row is ineligible.
    """

    if str(record.get("status") or "") != "ready":
        return None
    if str(record.get("asset_class") or "") != "i360_row_video":
        return None
    path_metadata = _mapping(record.get("path_metadata"))
    extracted = _mapping(record.get("extracted_metadata"))
    spatial = _mapping(extracted.get("spatial_assignment"))
    capture_date = _text(path_metadata.get("capture_date"))
    block_id = _text(spatial.get("block_id"))
    relative_set_path = _text(record.get("relative_set_path"))
    match = _I360_SEGMENT_SET_RE.match(relative_set_path)
    if not match or not capture_date or not block_id:
        return None
    try:
        start_at = datetime.strptime(
            f"{match.group('date')}{match.group('time')}",
            "%Y%m%d%H%M%S",
        )
    except ValueError:
        return None
    return {
        "record": record,
        "path_metadata": path_metadata,
        "capture_date": capture_date,
        "block_id": block_id,
        "parent": match.group("parent"),
        "token": f"{match.group('date')}_{match.group('time')}_{match.group('seq')}",
        "start_at": start_at,
    }


def _i360_validation_clusters(
    members: Sequence[Mapping[str, Any]],
) -> list[list[dict[str, Any]]]:
    """Partition I360 evidence into date/block timestamp-adjacency clusters.

    Args:
        members: Eligible normalized validation evidence records.

    Returns:
        Time-ordered clusters with no gap greater than the documented maximum.
    """

    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for member in members:
        groups.setdefault(
            (str(member["capture_date"]), str(member["block_id"])),
            [],
        ).append(dict(member))
    clusters: list[list[dict[str, Any]]] = []
    for group in groups.values():
        current: list[dict[str, Any]] = []
        for member in sorted(group, key=lambda item: item["start_at"]):
            if (
                not current
                or (member["start_at"] - current[-1]["start_at"]).total_seconds()
                <= I360_MAX_SEGMENT_GAP_SECONDS
            ):
                current.append(member)
                continue
            clusters.append(current)
            current = [member]
        if current:
            clusters.append(current)
    return clusters


def _merge_i360_validation_cluster(cluster: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build one actionable sorted-validation row for an I360 timestamp cluster.

    Args:
        cluster: Adjacent, same-block I360 validation evidence in time order.

    Returns:
        A ready merged validation row with action-group audit evidence.
    """

    first = cluster[0]
    last = cluster[-1]
    set_name = f"{first['token']}--{last['token']}"
    relative_set_path = f"{first['parent']}/{set_name}"
    path_metadata = dict(first["path_metadata"])
    path_metadata.update({"source": "i360", "set_name": set_name})
    member_records = [member["record"] for member in cluster]
    merged = deepcopy(dict(first["record"]))
    extracted = dict(merged.get("extracted_metadata") or {})
    extracted["i360_action_group"] = _i360_validation_group_payload(
        cluster,
        relative_set_path=relative_set_path,
        set_name=set_name,
    )
    merged.update(
        {
            "relative_set_path": relative_set_path,
            "file_count": sum(int(record.get("file_count") or 0) for record in member_records),
            "total_size": sum(int(record.get("total_size") or 0) for record in member_records),
            "by_role": _combined_by_role(member_records),
            "path_metadata": path_metadata,
            "extracted_metadata": extracted,
            "findings": [],
            "status": "ready",
        }
    )
    return merged


def _combined_by_role(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Sum file-role counts across records merged into one I360 action set.

    Args:
        records: Sorted validation rows selected for the merged action set.

    Returns:
        Alphabetically ordered integer file-role counts, excluding malformed values.
    """

    counts: dict[str, int] = {}
    for record in records:
        for role, count in _mapping(record.get("by_role")).items():
            try:
                counts[str(role)] = counts.get(str(role), 0) + int(count)
            except (TypeError, ValueError):
                continue
    return dict(sorted(counts.items()))


def _i360_validation_group_payload(
    cluster: Sequence[Mapping[str, Any]],
    *,
    relative_set_path: str,
    set_name: str,
) -> dict[str, Any]:
    """Build audit evidence carried by one grouped sorted-I360 validation record.

    Args:
        cluster: Adjacent, same-block I360 validation evidence in time order.
        relative_set_path: Virtual path assigned to the grouped validation record.
        set_name: Grouped set-name token derived from the first and last segments.

    Returns:
        JSON-compatible grouping action, membership, spatial, and timestamp evidence.
    """

    first = cluster[0]
    capture_date = str(first["capture_date"])
    return {
        "action": "group_i360_videos",
        "group_id": _set_id_for_path("i360", capture_date, set_name, relative_set_path),
        "group_kind": "i360_same_block_adjacent_videos",
        "grouped_for": "moves_and_actions",
        "block_id": str(first["block_id"]),
        "capture_date": capture_date,
        "relative_set_path": relative_set_path,
        "max_gap_seconds": I360_MAX_SEGMENT_GAP_SECONDS,
        "member_relative_set_paths": [
            _text(member["record"].get("relative_set_path")) for member in cluster
        ],
        "segments": [
            {
                "relative_set_path": _text(member["record"].get("relative_set_path")),
                "start_at": member["start_at"].isoformat(),
                "gap_from_previous_seconds": (
                    round(
                        (member["start_at"] - cluster[index - 1]["start_at"]).total_seconds(),
                        3,
                    )
                    if index
                    else None
                ),
                "spatial_assignment": dict(
                    _mapping(
                        _mapping(member["record"].get("extracted_metadata")).get(
                            "spatial_assignment"
                        )
                    )
                ),
            }
            for index, member in enumerate(cluster)
        ],
    }


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return a mapping value without requiring callers to branch on malformed report fields.

    Args:
        value: Report value expected to contain a mapping.

    Returns:
        The supplied mapping, or an empty mapping when the value has another shape.
    """

    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    """Normalize an optional report value into stripped text.

    Args:
        value: Arbitrary report value that may be absent or blank.

    Returns:
        Stripped text, or an empty string for false-like values.
    """

    return str(value or "").strip()


__all__ = [
    "I360_MAX_SEGMENT_GAP_SECONDS",
    "group_sorted_i360_validation_sets",
    "replace_grouped_i360_file_parents",
]
