"""Shared helpers for map-ingestion sorting-candidate report payloads.

The ingestion report chain passes ``sorting_candidate`` mappings between asset
organization, derivative planning, storage-location, STAC registration, and
approval stages. These helpers keep the ready-state contract and skip-reason
strings in one place while preserving each stage's existing report schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SORTING_CANDIDATE_NOT_READY_REASON = "sorting_candidate_not_ready"
SORTING_CANDIDATE_REVIEW_FIELDS = (
    "status",
    "destination_prefix",
    "destination_uri",
    "block_id",
    "capture_date",
)
SORTING_STATUS_READY = "ready"


def sorting_candidate(item: Mapping[str, Any]) -> dict[str, Any]:
    """Return a mutable copy of an item's sorting-candidate payload.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        A shallow ``dict`` copy when the payload is mapping-like; otherwise an empty dict.
    """

    value = item.get("sorting_candidate")
    return dict(value) if isinstance(value, Mapping) else {}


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
    candidate = dict(value) if isinstance(value, Mapping) else {}
    item["sorting_candidate"] = candidate
    return candidate


def sorting_candidate_status(item: Mapping[str, Any]) -> str:
    """Return the normalized status string for one report item's sorting candidate."""

    return str(sorting_candidate(item).get("status") or "")


def sorting_candidate_reasons(item: Mapping[str, Any]) -> list[Any]:
    """Return the candidate review reasons as a list for report serialization."""

    return list(sorting_candidate(item).get("reasons") or [])


def sorting_candidate_review_payload(item: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable review-summary subset of a sorting candidate.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        Candidate fields shown in review queue and preview payloads. Missing values remain
        ``None`` so serialized report schemas keep their existing field names.
    """

    candidate = sorting_candidate(item)
    return {field: candidate.get(field) for field in SORTING_CANDIDATE_REVIEW_FIELDS}


def is_ready_sorting_candidate(item: Mapping[str, Any]) -> bool:
    """Return whether an item has the canonical ready sorting-candidate status."""

    return sorting_candidate(item).get("status") == SORTING_STATUS_READY


def ready_sorting_candidate(item: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return the candidate payload only when it is ready for downstream stages.

    Args:
        item: Report set or set-like mapping that may contain ``sorting_candidate``.

    Returns:
        A mutable candidate copy when ``status`` is ``"ready"``; otherwise ``None``.
    """

    candidate = sorting_candidate(item)
    return candidate if candidate.get("status") == SORTING_STATUS_READY else None


__all__ = [
    "SORTING_CANDIDATE_NOT_READY_REASON",
    "SORTING_CANDIDATE_REVIEW_FIELDS",
    "SORTING_STATUS_READY",
    "is_ready_sorting_candidate",
    "mutable_sorting_candidate",
    "ready_sorting_candidate",
    "sorting_candidate",
    "sorting_candidate_reasons",
    "sorting_candidate_review_payload",
    "sorting_candidate_status",
]
