"""Test fleet-wide ThingsBoard-to-Influx missing-data planning."""

from pathlib import Path

import pytest

from dashboard.influxdb import fleet_backfill_planning
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    build_packets,
)
from dashboard.influxdb.fleet_backfill_planning import (
    plan_missing_points,
)
from dashboard.influxdb.fleet_backfill_serialization import line_protocol
from dashboard.influxdb.fleet_backfill_sources import match_sources


TARGET = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")


def _packet(timestamp_ms: int, frame_counter: int) -> SourcePacket:
    """Build a representative typed source packet."""

    return SourcePacket(
        target=TARGET,
        timestamp_ms=timestamp_ms,
        frame_counter=frame_counter,
        f_port="2",
        fields={
            "data_temperature": SourceValue(21.5, "float"),
            "data_s_flag": SourceValue(1, "integer"),
        },
    )


def test_build_packets_preserves_typed_payload_and_correlation_fields() -> None:
    """Project one complete ThingsBoard timestamp into a typed source packet."""

    packet_timestamp = 1_786_000_000_020
    packets, stats = build_packets(
        TARGET,
        [
            ("data_temperature", packet_timestamp, 21.5, None, None, None),
            ("f_cnt", packet_timestamp, None, 42, None, None),
            ("f_port", packet_timestamp, 2.0, None, None, None),
        ],
    )

    assert packets == [
        SourcePacket(
            target=TARGET,
            timestamp_ms=packet_timestamp,
            frame_counter=42,
            f_port="2",
            fields={"data_temperature": SourceValue(21.5, "float")},
        )
    ]
    assert stats == {"source_packets": 1, "source_payload_points": 1}


def test_match_sources_prefers_deveui_then_falls_back_to_names() -> None:
    """Match canonical targets without allowing a name collision to override DevEUI."""

    second = ChirpStackTarget("weather-app", "weather-1", "a840410000000002")
    matches, missing = match_sources(
        [TARGET, second],
        [
            {"id": "wrong-name", "name": TARGET.device_name},
            {"id": "by-eui", "name": "legacy-soil", "dev_eui": TARGET.dev_eui.upper()},
            {"id": "by-app", "name": second.application_name},
        ],
    )

    assert matches == {TARGET: "by-eui", second: "by-app"}
    assert missing == []


def test_matched_packet_uses_canonical_time_and_only_plans_missing_field() -> None:
    """Use the exact Influx event time when one payload measurement was dropped."""

    packet = _packet(1_786_000_000_020, 42)
    influx_ns = 1_786_000_000_000_123_456
    planned, stats = plan_missing_points(
        [packet],
        frame_times={(TARGET.device_name, 42): [influx_ns]},
        payload_presence={
            (TARGET.device_name, "device_frmpayload_data_temperature", influx_ns)
        },
    )

    assert len(planned) == 1
    assert planned[0].timestamp_ns == influx_ns
    assert planned[0].source_key == "data_s_flag"
    assert planned[0].whole_packet_missing is False
    assert stats["field_only_missing_points"] == 1
    assert stats["already_present_points"] == 1


def test_missing_packet_uses_thingsboard_timestamp_without_delta() -> None:
    """Use the retained sink timestamp only when no matching Influx frame exists."""

    packet = _packet(1_786_000_000_020, 42)
    planned, stats = plan_missing_points([packet], frame_times={}, payload_presence=set())

    assert {point.timestamp_ns for point in planned} == {1_786_000_000_020_000_000}
    assert all(point.whole_packet_missing for point in planned)
    assert stats["missing_packets"] == 1
    assert stats["planned_points"] == 2


def test_line_protocol_uses_numeric_s_flag_schema() -> None:
    """Represent the shared s_flag measurement as a canonical Influx float."""

    packet = _packet(1_786_000_000_020, 42)
    planned, _ = plan_missing_points([packet], frame_times={}, payload_presence=set())
    line = line_protocol(next(point for point in planned if point.source_key == "data_s_flag"))

    assert line.startswith("device_frmpayload_data_s_flag,application_name=soil-app")
    assert "value=1.0" in line
    assert line.endswith(" 1786000000020000000")


def test_stale_counter_reuse_does_not_match_a_distant_packet() -> None:
    """Treat a reused frame counter outside the correlation tolerance as missing."""

    packet = _packet(1_786_000_000_020, 42)
    planned, stats = plan_missing_points(
        [packet],
        frame_times={(TARGET.device_name, 42): [1_700_000_000_000_000_000]},
        payload_presence=set(),
    )

    assert all(point.whole_packet_missing for point in planned)
    assert stats["missing_packets"] == 1


def test_corrected_numeric_codec_field_uses_thingsboard_numeric_type() -> None:
    """Use a float for a decoder field that ThingsBoard stores numerically."""

    packet = SourcePacket(
        target=TARGET,
        timestamp_ms=1_786_000_000_020,
        frame_counter=42,
        f_port="2",
        fields={"data_temp_SOIL": SourceValue(12.5, "float")},
    )
    planned, _ = plan_missing_points([packet], frame_times={}, payload_presence=set())

    assert "value=12.5" in line_protocol(planned[0])


def test_canonical_numeric_field_rejects_thingsboard_string_storage() -> None:
    """Fail closed if ThingsBoard no longer matches the numeric sensor schema."""

    packet = SourcePacket(
        target=TARGET,
        timestamp_ms=1_786_000_000_020,
        frame_counter=42,
        f_port="2",
        fields={"data_water_SOIL": SourceValue("12.5", "string")},
    )
    planned, _ = plan_missing_points([packet], frame_times={}, payload_presence=set())

    with pytest.raises(ValueError, match="canonical numeric field"):
        line_protocol(planned[0])


def test_cli_and_rebuild_consume_direct_owners() -> None:
    """Keep commands thin and packet/planning/serialization owners direct."""

    repository = Path(__file__).resolve().parents[1]
    command_source = (
        repository / "dashboard/influxdb/backfill_thingsboard_fleet.py"
    ).read_text(encoding="utf-8")
    rebuild_source = (
        repository / "dashboard/influxdb/rebuild_dragino_numeric_history.py"
    ).read_text(encoding="utf-8")
    planning_source = (repository / "dashboard/influxdb/fleet_backfill_planning.py").read_text(
        encoding="utf-8"
    )
    packets_source = (repository / "dashboard/influxdb/fleet_backfill_packets.py").read_text(
        encoding="utf-8"
    )
    influx_source = (repository / "dashboard/influxdb/fleet_backfill_influx.py").read_text(
        encoding="utf-8"
    )

    assert "def build_packets(" not in command_source
    assert "def match_sources(" not in command_source
    assert "def frame_times(" not in command_source
    assert "backfill_thingsboard_fleet" not in rebuild_source
    assert "fleet._" not in rebuild_source
    assert "def build_packets(" not in planning_source
    assert "def line_protocol(" not in planning_source
    assert "line_protocol" not in packets_source
    assert "fleet_backfill_packets import build_packets" in command_source
    assert "fleet_backfill_serialization import line_protocol" in influx_source
    assert not hasattr(fleet_backfill_planning, "ChirpStackTarget")
    assert not hasattr(fleet_backfill_planning, "SourcePacket")
    assert not hasattr(fleet_backfill_planning, "SourceValue")
    assert not hasattr(fleet_backfill_planning, "build_packets")
    assert not hasattr(fleet_backfill_planning, "line_protocol")
