"""Cluster I360 records with one shared timestamp-adjacency policy.

Sorted validation and unsorted action reports retain separate record contracts. They adapt
eligible records to :class:`I360TimestampMember` and use this module only for the common
date/block partitioning, timestamp ordering, and maximum-gap rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Generic, TypeVar


_MemberT = TypeVar("_MemberT")

I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60


@dataclass(frozen=True)
class I360TimestampMember(Generic[_MemberT]):
    """Pair an owner-specific I360 record with the common clustering evidence.

    Attributes:
        value: Original record retained by the caller's report owner.
        capture_date: Canonical capture-date value used to keep different days separate.
        block_id: Canonical field-block value used to keep different assignments separate.
        start_at: Segment start timestamp used to order and join adjacent records.
    """

    value: _MemberT
    capture_date: str
    block_id: str
    start_at: datetime


def cluster_i360_timestamp_members(
    members: Sequence[I360TimestampMember[_MemberT]],
    *,
    max_gap_seconds: int = I360_MAX_SEGMENT_GAP_SECONDS,
) -> list[list[_MemberT]]:
    """Partition I360 records by date/block and adjacent segment timestamps.

    The returned clusters preserve the first-seen date/block group order. Records within each
    cluster are sorted by ``start_at``; a cluster ends when the gap from its previous record
    exceeds ``max_gap_seconds``.

    Args:
        members: Owner-specific records paired with normalized grouping evidence.
        max_gap_seconds: Largest inclusive gap that keeps consecutive segments together.

    Returns:
        Timestamp-ordered clusters containing the original ``value`` objects.
    """

    grouped: dict[tuple[str, str], list[I360TimestampMember[_MemberT]]] = {}
    for member in members:
        grouped.setdefault((member.capture_date, member.block_id), []).append(member)

    clusters: list[list[_MemberT]] = []
    for group in grouped.values():
        current: list[I360TimestampMember[_MemberT]] = []
        for member in sorted(group, key=lambda item: item.start_at):
            if (
                not current
                or (member.start_at - current[-1].start_at).total_seconds() <= max_gap_seconds
            ):
                current.append(member)
                continue
            clusters.append([item.value for item in current])
            current = [member]
        if current:
            clusters.append([item.value for item in current])
    return clusters


__all__ = [
    "I360_MAX_SEGMENT_GAP_SECONDS",
    "I360TimestampMember",
    "cluster_i360_timestamp_members",
]
