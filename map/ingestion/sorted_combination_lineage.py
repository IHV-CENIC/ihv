"""Resolve sorted combination candidates against durable lineage markers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from pathlib import PurePosixPath
from typing import Any

from map.ingestion.value_helpers import mapping_or_empty as _mapping
from map.ingestion.value_helpers import report_text as _text

TRACKED_COMBINATION = "tracked_combination"
TRACKED_COMBINATION_PENDING_MARKER = "tracked_combination_pending_marker"
_COMBINATION_MARKER_PREFIX = "_COMBINED SET - continues "


def annotate_sorted_combination_lineage(
    set_records: Sequence[Mapping[str, Any]],
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Mark candidates accepted only when every reciprocal marker is present."""
    marker_names_by_parent = _combination_markers_by_parent(files)
    records = [deepcopy(dict(item)) for item in set_records]
    for record in records:
        _annotate_record_candidates(record, marker_names_by_parent)
    return records


def _combination_markers_by_parent(
    files: Sequence[Mapping[str, Any]],
) -> dict[str, set[str]]:
    """Index durable combination marker names by their containing set path."""

    marker_names_by_parent: dict[str, set[str]] = {}
    for item in files:
        parent = _text(item.get("relative_parent"))
        name = _file_name(item)
        if parent and name.startswith(_COMBINATION_MARKER_PREFIX):
            marker_names_by_parent.setdefault(parent, set()).add(name)
    return marker_names_by_parent


def _annotate_record_candidates(
    record: dict[str, Any],
    marker_names_by_parent: Mapping[str, set[str]],
) -> None:
    """Replace one record's combination candidates with lineage-aware copies."""
    extracted = dict(_mapping(record.get("extracted_metadata")))
    candidates = extracted.get("combination_candidates")
    if not isinstance(candidates, list):
        return
    extracted["combination_candidates"] = [
        _annotated_candidate(value, marker_names_by_parent)
        for value in candidates
        if isinstance(value, Mapping)
    ]
    record["extracted_metadata"] = extracted


def _annotated_candidate(
    value: Mapping[str, Any],
    marker_names_by_parent: Mapping[str, set[str]],
) -> dict[str, Any]:
    """Copy one combination candidate and attach its durable marker status."""
    candidate = dict(value)
    expected, present = _candidate_marker_identities(candidate, marker_names_by_parent)
    missing = sorted(expected.difference(present))
    candidate["lineage_tracking"] = {
        "classification": (
            TRACKED_COMBINATION
            if expected and not missing
            else TRACKED_COMBINATION_PENDING_MARKER
        ),
        "expected_marker_count": len(expected),
        "present_marker_count": len(present),
        "missing_markers": missing,
    }
    return candidate


def _candidate_marker_identities(
    candidate: Mapping[str, Any],
    marker_names_by_parent: Mapping[str, set[str]],
) -> tuple[set[str], set[str]]:
    """Return expected and present reciprocal marker identities for one candidate."""
    expected: set[str] = set()
    present: set[str] = set()
    for plan in candidate.get("lineage_marker_plans") or []:
        if not isinstance(plan, Mapping):
            continue
        parent = _text(plan.get("relative_set_path"))
        name = _text(plan.get("file_name"))
        if not parent or not name:
            continue
        identity = f"{parent}/{name}"
        expected.add(identity)
        if name in marker_names_by_parent.get(parent, set()):
            present.add(identity)
    return expected, present


def combination_tracking_classification(candidate: Mapping[str, Any]) -> str:
    """Return the durable tracking state for one combination candidate."""

    classification = _text(_mapping(candidate.get("lineage_tracking")).get("classification"))
    if classification == TRACKED_COMBINATION:
        return TRACKED_COMBINATION
    return TRACKED_COMBINATION_PENDING_MARKER


def _file_name(item: Mapping[str, Any]) -> str:
    """Return one inventory record's normalized base name."""

    return _text(item.get("file_name")) or PurePosixPath(_text(item.get("relative_path"))).name


__all__ = [
    "TRACKED_COMBINATION",
    "TRACKED_COMBINATION_PENDING_MARKER",
    "annotate_sorted_combination_lineage",
    "combination_tracking_classification",
]
