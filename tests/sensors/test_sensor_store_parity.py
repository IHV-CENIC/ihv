"""Packet-identity parity matching regressions."""

import pytest

from sensors.reconciliation import sensor_store_parity
from sensors.reconciliation.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)


def test_frame_parity_matches_sink_timestamp_offsets_and_counter_resets() -> None:
    """Use timestamp locality to disambiguate counters reused after a reset."""

    thingsboard = [
        FrameIdentity(1_000, 10),
        FrameIdentity(2_000, 11),
        FrameIdentity(1_000_000, 10),
    ]
    postgres = [
        FrameIdentity(1_100, 10),
        FrameIdentity(1_000_120, 10),
        FrameIdentity(3_000, 12),
    ]

    matched, thingsboard_only, postgres_only = match_frame_identities(
        thingsboard,
        postgres,
        tolerance_ms=500,
    )

    assert matched == [
        (FrameIdentity(1_000, 10), FrameIdentity(1_100, 10)),
        (FrameIdentity(1_000_000, 10), FrameIdentity(1_000_120, 10)),
    ]
    assert thingsboard_only == [FrameIdentity(2_000, 11)]
    assert postgres_only == [FrameIdentity(3_000, 12)]


def test_frame_parity_does_not_reuse_one_candidate_or_cross_boundary() -> None:
    """One retained sink row can match only once and never outside the tolerance."""

    matched, thingsboard_only, postgres_only = match_frame_identities(
        [FrameIdentity(1_000, 3), FrameIdentity(1_100, 3)],
        [FrameIdentity(1_050, 3), FrameIdentity(2_000, 3)],
        tolerance_ms=100,
    )

    assert len(matched) == 1
    assert thingsboard_only == [FrameIdentity(1_100, 3)]
    assert postgres_only == [FrameIdentity(2_000, 3)]
    with pytest.raises(ValueError, match="non-negative"):
        match_frame_identities([], [], tolerance_ms=-1)
    assert not hasattr(sensor_store_parity, "FrameIdentity")
    assert not hasattr(sensor_store_parity, "match_frame_identities")
    assert not hasattr(sensor_store_parity, "_read_thingsboard_payload_digests")
    assert not hasattr(sensor_store_parity, "_read_postgres_payload_digests")
    assert not hasattr(sensor_store_parity, "parse_timestamp")
    assert not hasattr(sensor_store_parity, "read_thingsboard_frames")
    assert not hasattr(sensor_store_parity, "read_postgres_frames")


def test_frame_parity_prefers_the_earlier_frame_on_an_equal_distance_tie() -> None:
    """Break an equal-distance tie toward the earlier retained frame."""

    matched, thingsboard_only, postgres_only = match_frame_identities(
        [FrameIdentity(1_050, 7)],
        [FrameIdentity(1_000, 7), FrameIdentity(1_100, 7)],
        tolerance_ms=100,
    )

    assert matched == [(FrameIdentity(1_050, 7), FrameIdentity(1_000, 7))]
    assert thingsboard_only == []
    assert postgres_only == [FrameIdentity(1_100, 7)]


def test_frame_parity_looks_past_a_claimed_frame_to_a_further_free_one() -> None:
    """Keep searching outward when the nearest in-tolerance frame is already matched."""

    matched, thingsboard_only, postgres_only = match_frame_identities(
        [FrameIdentity(1_010, 5), FrameIdentity(1_020, 5)],
        [FrameIdentity(1_000, 5), FrameIdentity(1_200, 5)],
        tolerance_ms=300,
    )

    assert matched == [
        (FrameIdentity(1_010, 5), FrameIdentity(1_000, 5)),
        (FrameIdentity(1_020, 5), FrameIdentity(1_200, 5)),
    ]
    assert thingsboard_only == []
    assert postgres_only == []


def test_frame_parity_treats_the_tolerance_boundary_as_inclusive() -> None:
    """Match at exactly the tolerance and reject one millisecond beyond it."""

    at_boundary, _, _ = match_frame_identities(
        [FrameIdentity(1_000, 9)],
        [FrameIdentity(1_100, 9)],
        tolerance_ms=100,
    )
    beyond_boundary, unmatched_source, unmatched_candidate = match_frame_identities(
        [FrameIdentity(1_000, 9)],
        [FrameIdentity(1_100, 9)],
        tolerance_ms=99,
    )

    assert at_boundary == [(FrameIdentity(1_000, 9), FrameIdentity(1_100, 9))]
    assert beyond_boundary == []
    assert unmatched_source == [FrameIdentity(1_000, 9)]
    assert unmatched_candidate == [FrameIdentity(1_100, 9)]


def test_frame_parity_reports_unclaimed_candidates_in_their_input_order() -> None:
    """Report leftover PostgreSQL frames as given, not in the sorted search order."""

    matched, thingsboard_only, postgres_only = match_frame_identities(
        [FrameIdentity(2_010, 1)],
        [FrameIdentity(3_000, 1), FrameIdentity(1_000, 1), FrameIdentity(2_000, 1)],
        tolerance_ms=50,
    )

    assert matched == [(FrameIdentity(2_010, 1), FrameIdentity(2_000, 1))]
    assert thingsboard_only == []
    assert postgres_only == [FrameIdentity(3_000, 1), FrameIdentity(1_000, 1)]
