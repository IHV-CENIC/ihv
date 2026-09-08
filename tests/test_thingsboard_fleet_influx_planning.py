"""Pure ThingsBoard-to-Influx fleet backfill planning regressions."""

import pytest

from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    build_packets,
)
from dashboard.influxdb.fleet_backfill_planning import PlannedPoint, plan_missing_points
from dashboard.influxdb.fleet_backfill_serialization import line_protocol
from dashboard.influxdb.fleet_backfill_sources import match_sources


TARGET = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")


def _packet(timestamp_ms: int, frame_counter: int) -> SourcePacket:
    """Build a representative typed source packet.

    Args:
        timestamp_ms: Retained ThingsBoard packet timestamp in Unix milliseconds.
        frame_counter: LoRaWAN frame counter used for Influx correlation.

    Returns:
        Typed packet containing representative numeric and integer payload fields.
    """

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


def test_build_packets_maps_raw_sum_alias_to_canonical_measurement() -> None:
    """Reuse the established Influx measurement when ThingsBoard calls it ``data_sum``."""

    packet_timestamp = 1_786_000_000_020
    packets, stats = build_packets(
        TARGET,
        [
            ("data_sum", packet_timestamp, None, None, "raw payload", None),
            ("f_cnt", packet_timestamp, None, 42, None, None),
            ("f_port", packet_timestamp, 2.0, None, None, None),
        ],
    )

    assert packets[0].fields == {"data_data_sum": SourceValue("raw payload", "string")}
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
    assert stats["planned_points"] == 3
    frame_point = next(point for point in planned if point.measurement == "device_uplink")
    assert line_protocol(frame_point).startswith(
        "device_uplink,application_name=soil-app,dev_eui=a840410000000001,"
        "device_name=soil-1,f_port=2 f_cnt=42i "
    )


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


@pytest.mark.parametrize(
    ("source_key", "source", "field"),
    [
        ("data_temperature", SourceValue(12, "integer"), "value=12.0"),
        ("data_s_flag", SourceValue(0, "integer"), "value=0.0"),
        ("data_note", SourceValue('a\r\nb"c', "string"), r'value="ab\"c"'),
        ("data_flag", SourceValue(False, "boolean"), "value=false"),
        ("f_cnt", SourceValue(42.0, "float"), "f_cnt=42i"),
    ],
)
def test_line_protocol_preserves_field_type_policy(
    source_key: str, source: SourceValue, field: str
) -> None:
    """Keep sensor float, sanitized string, boolean, and frame-counter integer contracts."""

    point = PlannedPoint(TARGET, 123456789, "2", source_key, source, True)

    assert line_protocol(point).endswith(f" {field} 123456789")


@pytest.mark.parametrize("source_key", ["data_temperature", "data_s_flag"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_line_protocol_rejects_nonfinite_generic_and_canonical_numbers(
    source_key: str, value: float
) -> None:
    """Reject non-finite numbers with the same error contract for both numeric paths."""

    point = PlannedPoint(TARGET, 123456789, "2", source_key, SourceValue(value, "float"), True)

    with pytest.raises(ValueError, match="non-finite sensor value") as error:
        line_protocol(point)
    assert isinstance(error.value.__cause__, ValueError)
