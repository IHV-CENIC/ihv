"""Packet-identity parity matching regressions."""

import pytest

from dashboard.chirpstack import sensor_store_parity
from dashboard.chirpstack.sensor_store_frame_identity import (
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
