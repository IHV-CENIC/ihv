"""Normalize direct operator form values and reviewed path components.

The review-action Dagster job accepts direct form fields alongside an editable
CSV. This module owns form-list, JSON override, and generated path values.
Editable CSV action policy lives in :mod:`ingestion.review.review_sheet_decisions`.
"""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence


def parse_set_id_list(value: str | Sequence[str] | None) -> list[str]:
    """Parse newline, comma, or sequence-based set-id form input.

    Text values support the compact comma-separated format used in Dagster Launchpad fields and
    the newline-separated format produced by some pasted operator notes. Sequence values are
    coerced item-by-item without splitting embedded commas.

    Args:
        value: Dagster form value, CLI value, or already split sequence of set IDs.

    Returns:
        Non-empty, stripped set IDs in input order.

    Examples:
        >>> parse_set_id_list("set-a\\nset-b, set-c")
        ['set-a', 'set-b', 'set-c']
    """

    if value is None:
        return []
    if isinstance(value, str):
        raw_items = value.replace(",", "\n").splitlines()
    else:
        raw_items = [str(item) for item in value]
    return [item.strip() for item in raw_items if item.strip()]


def parse_block_overrides(value: str | Mapping[str, Any] | None) -> dict[str, str]:
    """Parse set-id to block-id overrides from Dagster form input.

    Args:
        value: JSON object string or mapping whose keys are set IDs and values are reviewed
            block IDs.

    Returns:
        Cleaned set-id to block-id mapping with empty keys and values removed.

    Raises:
        json.JSONDecodeError: If a string value is not valid JSON.

    Examples:
        >>> parse_block_overrides('{"set-a": "H4", "": "ignored"}')
        {'set-a': 'H4'}
    """

    if value is None or value == "":
        return {}
    payload = json.loads(value) if isinstance(value, str) else dict(value)
    return {
        str(set_id).strip(): str(block_id).strip()
        for set_id, block_id in payload.items()
        if str(set_id).strip() and str(block_id).strip()
    }


def split_review_set_id(set_id: str, block_id: str) -> str:
    """Return a stable generated set ID for one split-block candidate.

    The generated ID keeps the original set identifier visible while adding a sanitized block
    suffix that can be approved by the existing sorting-approval workflow.

    Args:
        set_id: Original set ID.
        block_id: Reviewed block ID.

    Returns:
        Generated set ID namespaced by the sanitized block segment.
    """

    return f"{set_id}-split-{review_path_segment(block_id).lower()}"


def review_path_segment(value: str) -> str:
    """Return a safe path segment for reviewed destination components.

    The sanitizer is intentionally small and deterministic: it trims surrounding whitespace and
    slashes, replaces embedded slashes with ``-``, and supplies ``"unknown"`` for empty values.

    Args:
        value: Raw operator-provided or report-derived path component.

    Returns:
        Non-empty path segment with surrounding slashes removed and embedded slashes replaced.
    """

    return str(value).strip().strip("/").replace("/", "-") or "unknown"


__all__ = [
    "parse_block_overrides",
    "parse_set_id_list",
    "review_path_segment",
    "split_review_set_id",
]
