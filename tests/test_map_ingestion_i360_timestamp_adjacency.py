"""Tests for the shared I360 timestamp-adjacency owner boundary."""

from __future__ import annotations

from datetime import datetime

from map.ingestion import i360_timestamp_adjacency
from map.ingestion import sorted_i360_validation_grouping
from map.ingestion import unsorted_i360_segment_grouping
from map.ingestion.i360_timestamp_adjacency import (
    I360TimestampMember,
    cluster_i360_timestamp_members,
)


def _member(
    value: str,
    *,
    capture_date: str,
    block_id: str,
    hour: int,
    minute: int,
    second: int = 0,
) -> I360TimestampMember[str]:
    """Build timestamp evidence for one shared-policy test record.

    Args:
        value: Caller-owned record identifier.
        capture_date: Canonical capture date used by the common partition.
        block_id: Canonical field block used by the common partition.
        hour: UTC-like test hour for the segment timestamp.
        minute: Test minute for the segment timestamp.
        second: Test second for the segment timestamp.

    Returns:
        A timestamp member with the requested normalized grouping evidence.
    """

    return I360TimestampMember(
        value=value,
        capture_date=capture_date,
        block_id=block_id,
        start_at=datetime(2026, 1, 7, hour, minute, second),
    )


def test_timestamp_policy_partitions_orders_and_applies_an_inclusive_gap() -> None:
    """The common owner keeps date/block groups separate and joins exact-threshold segments."""

    clusters = cluster_i360_timestamp_members(
        [
            _member(
                "at-threshold", capture_date="2026-01-07", block_id="H4", hour=12, minute=15
            ),
            _member(
                "other-block", capture_date="2026-01-07", block_id="H5", hour=12, minute=0
            ),
            _member(
                "over-threshold",
                capture_date="2026-01-07",
                block_id="H4",
                hour=12,
                minute=30,
                second=1,
            ),
            _member("first", capture_date="2026-01-07", block_id="H4", hour=12, minute=0),
        ],
        max_gap_seconds=15 * 60,
    )

    assert clusters == [["first", "at-threshold"], ["over-threshold"], ["other-block"]]


def test_sorted_and_unsorted_owners_share_only_the_timestamp_policy() -> None:
    """Report owners retain their adapters while the policy lives centrally."""

    assert set(i360_timestamp_adjacency.__all__) == {
        "I360_MAX_SEGMENT_GAP_SECONDS",
        "I360TimestampMember",
        "cluster_i360_timestamp_members",
    }
    assert (
        sorted_i360_validation_grouping.I360_MAX_SEGMENT_GAP_SECONDS
        == i360_timestamp_adjacency.I360_MAX_SEGMENT_GAP_SECONDS
    )
    assert (
        unsorted_i360_segment_grouping.I360_MAX_SEGMENT_GAP_SECONDS
        == i360_timestamp_adjacency.I360_MAX_SEGMENT_GAP_SECONDS
    )
    assert "_i360_validation_clusters" not in sorted_i360_validation_grouping.__dict__
    assert "_i360_segment_clusters" not in unsorted_i360_segment_grouping.__dict__
