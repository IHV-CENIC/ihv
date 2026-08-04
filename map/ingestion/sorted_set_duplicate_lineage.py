"""Classify repeated sorted capture identities using inventory and lineage markers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from pathlib import PurePosixPath
from typing import Any

from map.ingestion.value_helpers import mapping_or_empty as _mapping
from map.ingestion.value_helpers import report_text as _text

_SPLIT_MARKER_PREFIX = "_SPLIT SET - from set "
_COMBINATION_MARKER_PREFIX = "_COMBINED SET - continues "


def annotate_sorted_set_duplicates(
    set_records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Annotate repeated source/date/set names as tracked, legacy, or true duplicates."""

    records = [deepcopy(dict(item)) for item in set_records]
    files_by_parent: dict[str, list[Mapping[str, Any]]] = {}
    for item in files:
        parent = _text(item.get("relative_parent"))
        if parent:
            files_by_parent.setdefault(parent, []).append(item)

    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for record in records:
        path = _mapping(record.get("path_metadata"))
        identity = (
            _text(path.get("capture_date")),
            _text(path.get("source")).lower(),
            _text(path.get("set_name")),
        )
        if all(identity):
            groups.setdefault(identity, []).append(record)

    for identity, members in groups.items():
        if len(members) < 2:
            continue
        paths = sorted(_text(member.get("relative_set_path")) for member in members)
        classification = _duplicate_classification(paths, files_by_parent)
        for member in members:
            _annotate_member(
                member,
                identity=identity,
                paths=paths,
                classification=classification,
            )
    return sorted(records, key=lambda item: _text(item.get("relative_set_path")))


def _duplicate_classification(
    paths: Sequence[str],
    files_by_parent: Mapping[str, Sequence[Mapping[str, Any]]],
) -> str:
    marker_names = {
        _file_name(item)
        for path in paths
        for item in files_by_parent.get(path, ())
        if _is_lineage_marker(_file_name(item))
    }
    if any(name.startswith(_SPLIT_MARKER_PREFIX) for name in marker_names):
        return "tracked_split"
    if any(name.startswith(_COMBINATION_MARKER_PREFIX) for name in marker_names):
        return "tracked_combination"

    inventories = [_inventory(path, files_by_parent.get(path, ())) for path in paths]
    if inventories and all(inventory == inventories[0] for inventory in inventories[1:]):
        if inventories[0]:
            return "true_duplicate"
        return "untracked_duplicate_candidate"
    return "untracked_legacy_split_candidate"


def _inventory(
    parent: str,
    files: Sequence[Mapping[str, Any]],
) -> tuple[tuple[str, int], ...]:
    prefix = f"{parent.strip('/')}/"
    items = []
    for item in files:
        file_name = _file_name(item)
        if _is_lineage_marker(file_name):
            continue
        relative_path = _text(item.get("relative_path"))
        suffix = relative_path.removeprefix(prefix) if relative_path else file_name
        items.append(
            (
                suffix,
                int(item.get("size") or 0),
            )
        )
    return tuple(sorted(items))


def _annotate_member(
    record: dict[str, Any],
    *,
    identity: tuple[str, str, str],
    paths: Sequence[str],
    classification: str,
) -> None:
    extracted = dict(_mapping(record.get("extracted_metadata")))
    extracted["duplicate_tracking"] = {
        "capture_identity": list(identity),
        "classification": classification,
        "relative_set_paths": list(paths),
        "tracked": classification.startswith("tracked_"),
    }
    record["extracted_metadata"] = extracted
    if classification.startswith("tracked_"):
        return
    findings = [
        dict(item) for item in record.get("findings") or [] if isinstance(item, Mapping)
    ]
    message = (
        "identical relative-path and byte-size inventories appear under multiple sorted "
        f"paths: {', '.join(paths)}"
        if classification == "true_duplicate"
        else (
            "repeated capture identity has matching name/size inventory but lacks complete "
            f"ETag proof or lineage markers: {', '.join(paths)}"
            if classification == "untracked_duplicate_candidate"
            else (
                "repeated capture identity has different inventories and no lineage marker; "
                f"review as a possible legacy split: {', '.join(paths)}"
            )
        )
    )
    finding = {
        "category": "duplicate_candidate",
        "priority": "high" if classification == "true_duplicate" else "medium",
        "message": message,
    }
    if finding not in findings:
        findings.append(finding)
    record["findings"] = findings
    record["status"] = "needs_review"


def _file_name(item: Mapping[str, Any]) -> str:
    return _text(item.get("file_name")) or PurePosixPath(_text(item.get("relative_path"))).name


def _is_lineage_marker(file_name: str) -> bool:
    return file_name.startswith((_SPLIT_MARKER_PREFIX, _COMBINATION_MARKER_PREFIX))


__all__ = ["annotate_sorted_set_duplicates"]
