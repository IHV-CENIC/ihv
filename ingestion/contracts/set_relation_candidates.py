"""Own the cross-set relation candidate collections stored on report sets.

Route-continuation, combination, and mixed combination-plus-split detection all attach their
findings to the same ``extracted_metadata`` collections. Each detector re-runs over the same
sets as sorted and unsorted reports are rebuilt, so appends must stay idempotent: a candidate
is identified by its subject boundary and its member set IDs, not by object identity.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from common.io.json_helpers import mapping_or_empty as _mapping


def append_unique_set_candidate(
    record: dict[str, Any],
    key: str,
    candidate: Mapping[str, Any],
    *,
    identity_fields: Sequence[str],
) -> None:
    """Append one relation candidate unless the collection already holds its equivalent.

    Args:
        record: Mutable set record receiving the candidate.
        key: Extracted-metadata collection that owns the candidate.
        candidate: Relation candidate to copy into the collection.
        identity_fields: Candidate fields naming the shared boundary, in preference order. The
            first populated field and the candidate's member set IDs form its identity.

    Side Effects:
        Replaces the record's extracted metadata with a copy whose ``key`` collection holds
        mutable copies of every retained candidate.
    """

    extracted = dict(_mapping(record.get("extracted_metadata")))
    candidates = [dict(item) for item in extracted.get(key) or [] if isinstance(item, Mapping)]
    identity = _candidate_identity(candidate, identity_fields)
    if all(_candidate_identity(item, identity_fields) != identity for item in candidates):
        candidates.append(dict(candidate))
    extracted[key] = candidates
    record["extracted_metadata"] = extracted


def _candidate_identity(
    candidate: Mapping[str, Any],
    identity_fields: Sequence[str],
) -> tuple[str, tuple[str, ...]]:
    """Return the boundary and member identity that makes one candidate unique."""

    subject = next(
        (str(candidate[field]) for field in identity_fields if candidate.get(field)),
        "",
    )
    return subject, tuple(str(value) for value in candidate.get("member_set_ids") or [])


__all__ = ["append_unique_set_candidate"]
