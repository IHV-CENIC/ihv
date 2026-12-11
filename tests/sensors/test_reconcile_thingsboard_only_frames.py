"""ThingsBoard-only frame recovery regressions."""

from __future__ import annotations

import pytest

from sensors.reconciliation.reconcile_thingsboard_only_frames import (
    recovered_packets,
    recovery_packets_from_rows,
    reported_frame_identities,
    sensor_uplink_from_packet,
)
from sensors.influxdb.fleet_backfill_packets import ChirpStackTarget


def test_thingsboard_only_packet_preserves_identity_payload_and_timestamp() -> None:
    """Project a missing packet into both Influx planning and canonical Postgres form."""

    target = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")
    packets = recovery_packets_from_rows(
        target,
        [
            ("data_temperature", 1_786_000_000_020, 21.5, None, None, None),
            ("f_cnt", 1_786_000_000_020, None, 42, None, None),
            ("f_port", 1_786_000_000_020, None, 2, None, None),
        ],
    )

    uplink = sensor_uplink_from_packet(packets[0])

    assert uplink.observed_at_ns == 1_786_000_000_020_000_000
    assert uplink.f_cnt == 42
    assert uplink.f_port == 2
    assert uplink.object == {"temperature": 21.5}
    assert uplink.sources == ("influxdb", "thingsboard_reconciled")


def _frame_rows(
    timestamp_ms: int, frame_counter: int
) -> list[tuple[str, int, object, object, object, object]]:
    """Return the three telemetry rows that make one recoverable ThingsBoard packet."""

    return [
        ("data_temperature", timestamp_ms, 21.5, None, None, None),
        ("f_cnt", timestamp_ms, None, frame_counter, None, None),
        ("f_port", timestamp_ms, None, 2, None, None),
    ]


def test_reported_identities_reject_duplicate_or_malformed_parity_entries() -> None:
    """A report entry that is not one distinct frame cannot stand in for a named one."""

    reported = [
        {"timestamp_ms": 1_786_000_000_020, "frame_counter": 42},
        {"timestamp_ms": 1_786_000_000_030, "frame_counter": 43},
    ]

    assert reported_frame_identities(reported, device_name="soil-1") == {
        (1_786_000_000_020, 42),
        (1_786_000_000_030, 43),
    }

    with pytest.raises(ValueError, match="invalid or duplicate parity identities"):
        reported_frame_identities(reported + [dict(reported[0])], device_name="soil-1")
    with pytest.raises(ValueError, match="invalid or duplicate parity identities"):
        reported_frame_identities([reported[0], "not-a-frame"], device_name="soil-1")


def test_recovered_packets_keep_only_the_frames_the_report_named() -> None:
    """Rows for neighbouring frames in the same day must not enter the plan."""

    target = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")
    rows = _frame_rows(1_786_000_000_020, 42) + _frame_rows(1_786_000_000_030, 43)

    packets = recovered_packets(
        rows,
        target=target,
        identities={(1_786_000_000_020, 42)},
    )

    assert [(item.timestamp_ms, item.frame_counter) for item in packets] == [
        (1_786_000_000_020, 42)
    ]


def test_recovered_packets_fail_when_the_source_drifted_since_the_report() -> None:
    """A frame the report named but the source no longer has must stop the plan."""

    target = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")

    with pytest.raises(ValueError, match="parity identities changed for soil-1"):
        recovered_packets(
            _frame_rows(1_786_000_000_020, 42),
            target=target,
            identities={(1_786_000_000_020, 42), (1_786_000_000_030, 43)},
        )
