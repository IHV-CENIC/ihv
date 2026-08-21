"""ThingsBoard-only frame recovery regressions."""

from dashboard.chirpstack.reconcile_thingsboard_only_frames import (
    recovery_packets_from_rows,
    sensor_uplink_from_packet,
)
from dashboard.influxdb.fleet_backfill_packets import ChirpStackTarget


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
