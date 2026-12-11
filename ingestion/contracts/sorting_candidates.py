"""Shared helpers for map-ingestion sorting-candidate report payloads.

The ingestion report chain passes ``sorting_candidate`` mappings between asset
organization, derivative planning, storage-location, STAC registration, and
approval stages. These helpers keep the ready-state contract and skip-reason
strings in one place while preserving each stage's existing report schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from common.io.json_helpers import mapping_or_empty as _mapping

SORTING_CANDIDATE_NOT_READY_REASON = "sorting_candidate_not_ready"
SORTING_CANDIDATE_REVIEW_FIELDS = (
    "status",
    "destination_prefix",
    "destination_uri",
    "block_id",
    "capture_date",
)
SORTING_STATUS_NEEDS_REVIEW = "needs_review"
SORTING_STATUS_READY = "ready"


def sorting_candidate(item: Mapping[str, Any]) -> dict[str, Any]:
    """Return a mutable copy of an item's sorting-candidate payload.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        A shallow ``dict`` copy when the payload is mapping-like; otherwise an empty dict.
    """

    return dict(_mapping(item.get("sorting_candidate")))


def mutable_sorting_candidate(item: dict[str, Any]) -> dict[str, Any]:
    """Return the mutable sorting-candidate mapping stored on a report item.

    Args:
        item: Mutable report set that owns a ``sorting_candidate`` field.

    Returns:
        The existing mutable candidate dict, or a new dict attached to ``item`` when the
        payload was missing or mapping-like but immutable.
    """

    value = item.get("sorting_candidate")
    if isinstance(value, dict):
        return value
    candidate = dict(_mapping(value))
    item["sorting_candidate"] = candidate
    return candidate


def require_sorting_review(item: dict[str, Any], reason: str) -> None:
    """Block automatic sorting of one report set and record why.

    Sets without a sorting candidate are left untouched: those stages have no automatic
    destination to withhold.

    Args:
        item: Mutable report set that may own a ``sorting_candidate`` payload.
        reason: Operator-facing explanation appended to the candidate's reasons.

    Side Effects:
        Replaces the item's sorting candidate with a copy whose status needs review and whose
        reasons contain ``reason`` exactly once.
    """

    value = item.get("sorting_candidate")
    if not isinstance(value, Mapping):
        return
    candidate = dict(value)
    candidate["status"] = SORTING_STATUS_NEEDS_REVIEW
    reasons = [str(existing) for existing in candidate.get("reasons") or []]
    if reason not in reasons:
        reasons.append(reason)
    candidate["reasons"] = reasons
    item["sorting_candidate"] = candidate


def sorting_candidate_status(item: Mapping[str, Any]) -> str:
    """Read the normalized status without copying the candidate payload."""

    return str(_mapping(item.get("sorting_candidate")).get("status") or "")


def sorting_candidate_reasons(item: Mapping[str, Any]) -> list[Any]:
    """Return an independent reasons list without copying the whole candidate."""

    return list(_mapping(item.get("sorting_candidate")).get("reasons") or [])


def sorting_candidate_review_payload(item: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable review-summary subset of a sorting candidate.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        A new mapping of candidate fields shown in review queues and previews. Values remain
        shared with the candidate; missing fields stay ``None``.
    """

    candidate = _mapping(item.get("sorting_candidate"))
    return {field: candidate.get(field) for field in SORTING_CANDIDATE_REVIEW_FIELDS}


def is_ready_sorting_candidate(item: Mapping[str, Any]) -> bool:
    """Return whether an item has the canonical ready sorting-candidate status."""

    return _mapping(item.get("sorting_candidate")).get("status") == SORTING_STATUS_READY


def ready_sorting_candidate(item: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return the candidate payload only when it is ready for downstream stages.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        A mutable candidate copy when ``status`` is ``"ready"``; otherwise ``None``.
    """

    candidate = _mapping(item.get("sorting_candidate"))
    return dict(candidate) if candidate.get("status") == SORTING_STATUS_READY else None


__all__ = [
    "SORTING_CANDIDATE_NOT_READY_REASON",
    "SORTING_CANDIDATE_REVIEW_FIELDS",
    "SORTING_STATUS_NEEDS_REVIEW",
    "SORTING_STATUS_READY",
    "is_ready_sorting_candidate",
    "mutable_sorting_candidate",
    "ready_sorting_candidate",
    "require_sorting_review",
    "sorting_candidate",
    "sorting_candidate_reasons",
    "sorting_candidate_review_payload",
    "sorting_candidate_status",
]
