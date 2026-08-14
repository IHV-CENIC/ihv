"""Test fleet-wide ThingsBoard-to-Influx missing-data planning."""

from pathlib import Path
from typing import Any

import pytest

from dashboard.influxdb import (
    fleet_backfill_contracts,
    fleet_backfill_execution,
    fleet_backfill_planning,
    fleet_backfill_reconciliation,
    fleet_backfill_reporting,
    fleet_backfill_source_planning,
)
from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings
from dashboard.influxdb.fleet_backfill_execution import execute_fleet_backfill
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    build_packets,
)
from dashboard.influxdb.fleet_backfill_planning import (
    PlannedPoint,
    plan_missing_points,
)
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


def test_fleet_execution_owns_live_planning_write_and_verification(
    monkeypatch: Any,
) -> None:
    """Run the typed effectful owner without routing live policy back through the command."""

    class _Connection:
        """Record whether the execution owner closes its ThingsBoard connection."""

        closed = False

        def close(self) -> None:
            """Mark the stub connection closed."""

            self.closed = True

    connection = _Connection()
    second = ChirpStackTarget("soil-app", "EM300-DI", "a840410000000002")
    targets = [TARGET, second]
    read_windows: list[tuple[str, int]] = []
    point = PlannedPoint(
        target=TARGET,
        timestamp_ns=1_786_000_000_020_000_000,
        f_port="2",
        source_key="data_temperature",
        source_value=SourceValue(21.5, "float"),
        whole_packet_missing=True,
    )

    monkeypatch.setattr(
        fleet_backfill_execution.psycopg2, "connect", lambda **kwargs: connection
    )
    monkeypatch.setattr(fleet_backfill_execution, "load_settings", lambda path: object())
    monkeypatch.setattr(
        fleet_backfill_execution,
        "discover_chirpstack_targets",
        lambda settings: targets,
    )
    monkeypatch.setattr(
        fleet_backfill_execution, "read_thingsboard_devices", lambda current: []
    )
    monkeypatch.setattr(
        fleet_backfill_execution,
        "match_sources",
        lambda current_targets, devices: ({TARGET: "tb-1", second: "tb-2"}, []),
    )
    monkeypatch.setattr(fleet_backfill_execution, "telemetry_key_ids", lambda current: [1, 2])
    monkeypatch.setattr(
        fleet_backfill_reconciliation,
        "frame_times",
        lambda *args, **kwargs: {},
    )
    monkeypatch.setattr(
        fleet_backfill_reconciliation,
        "payload_presence",
        lambda *args, **kwargs: {(TARGET.device_name, point.measurement, point.timestamp_ns)},
    )

    def read_rows(
        current: object,
        *,
        device_id: str,
        key_ids: list[int],
        start_ms: int,
        end_ms: int,
    ) -> list[tuple[str, int, object, object, object, object]]:
        """Record each matched source window and return no retained rows."""

        assert current is connection
        assert key_ids == [1, 2]
        assert end_ms > start_ms
        read_windows.append((device_id, start_ms))
        return []

    monkeypatch.setattr(fleet_backfill_source_planning, "read_telemetry_rows", read_rows)
    monkeypatch.setattr(
        fleet_backfill_source_planning,
        "build_packets",
        lambda target, rows: ([target], {"source_packets": 1}),
    )
    monkeypatch.setattr(
        fleet_backfill_source_planning,
        "plan_missing_points",
        lambda packets, **kwargs: (
            [point] if packets == [TARGET] else [],
            {"planned_points": 1 if packets == [TARGET] else 0},
        ),
    )
    monkeypatch.setattr(
        fleet_backfill_execution,
        "write_points",
        lambda *args, **kwargs: [204],
    )

    report = execute_fleet_backfill(
        FleetBackfillSettings(
            chirpstack_env=Path(".env"),
            influx_url="http://influx",
            org="org",
            bucket="bucket",
            tb_host="thingsboard",
            tb_port=5432,
            tb_db="thingsboard",
            tb_user="postgres",
            start="2026-07-31T16:08:00Z",
            end="2026-08-01T00:00:00Z",
            batch_lines=2_500,
            apply=True,
            replay_existing=False,
        ),
        "influx-token",
        "thingsboard-password",
    )

    assert connection.closed is True
    assert [item[0] for item in read_windows] == ["tb-1", "tb-2"]
    assert read_windows[0][1] > 0
    assert read_windows[1] == ("tb-2", 0)
    assert report["planned_point_count"] == 1
    assert report["written_point_count"] == 1
    assert report["write_http_statuses"] == [204]
    assert report["post_write_remaining_point_count"] == 0
    assert report["token_in_report"] is False


def test_fleet_execution_rejects_unapplied_replay_before_live_reads() -> None:
    """Replay admission should fail before opening either live data source."""

    settings = FleetBackfillSettings(
        chirpstack_env=Path(".env"),
        influx_url="http://influx",
        org="org",
        bucket="bucket",
        tb_host="thingsboard",
        tb_port=5432,
        tb_db="thingsboard",
        tb_user="postgres",
        start="2026-07-31T16:08:00Z",
        end="2026-08-01T00:00:00Z",
        batch_lines=2_500,
        apply=False,
        replay_existing=True,
    )

    with pytest.raises(ValueError, match="--replay-existing requires --apply"):
        execute_fleet_backfill(settings, "token", "password")


def test_cli_and_rebuild_consume_direct_owners() -> None:
    """Keep commands thin and fleet contracts, execution, and reporting directly owned."""

    repository = Path(__file__).resolve().parents[1]
    command_source = (
        repository / "dashboard/influxdb/backfill_thingsboard_fleet.py"
    ).read_text(encoding="utf-8")
    execution_source = (
        repository / "dashboard/influxdb/fleet_backfill_execution.py"
    ).read_text(encoding="utf-8")
    contracts_source = (
        repository / "dashboard/influxdb/fleet_backfill_contracts.py"
    ).read_text(encoding="utf-8")
    reporting_source = (
        repository / "dashboard/influxdb/fleet_backfill_reporting.py"
    ).read_text(encoding="utf-8")
    reconciliation_source = (
        repository / "dashboard/influxdb/fleet_backfill_reconciliation.py"
    ).read_text(encoding="utf-8")
    source_planning_source = (
        repository / "dashboard/influxdb/fleet_backfill_source_planning.py"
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
    assert "psycopg2" not in command_source
    assert "plan_missing_points" not in command_source
    assert "payload_presence" not in command_source
    assert "write_points" not in command_source
    assert "def execute_fleet_backfill(" not in command_source
    assert "fleet_backfill_contracts import" in command_source
    assert "execute_fleet_backfill as _execute_fleet_backfill" in command_source
    assert "class FleetBackfillSettings" in contracts_source
    assert "def validated_backfill_window(" in contracts_source
    assert "def execute_fleet_backfill(" in execution_source
    assert "validated_backfill_window(settings)" in execution_source
    assert "def plan_source_points(" not in execution_source
    assert "def plan_source_points(" in source_planning_source
    assert "def read_fleet_frame_times(" not in execution_source
    assert "def read_fleet_payload_presence(" not in execution_source
    assert "def missing_planned_points(" not in execution_source
    assert "def read_fleet_frame_times(" in reconciliation_source
    assert "def read_fleet_payload_presence(" in reconciliation_source
    assert "def missing_planned_points(" in reconciliation_source
    assert "def build_fleet_backfill_report(" in reporting_source
    assert "def measurement_counts(" in reporting_source
    assert "build_fleet_backfill_report(" in execution_source
    assert "class FleetBackfillSettings" not in execution_source
    assert "def _validated_window(" not in execution_source
    assert "def _backfill_report(" not in execution_source
    assert "def _measurement_counts(" not in execution_source
    for pure_owner in (
        contracts_source,
        reconciliation_source,
        reporting_source,
        source_planning_source,
    ):
        assert "psycopg2" not in pure_owner
        assert "load_settings" not in pure_owner
        assert "write_points" not in pure_owner
    assert "backfill_thingsboard_fleet" not in rebuild_source
    assert "fleet._" not in rebuild_source
    assert "def build_packets(" not in planning_source
    assert "def line_protocol(" not in planning_source
    assert "line_protocol" not in packets_source
    assert "fleet_backfill_packets import" not in command_source
    assert "fleet_backfill_packets import" not in execution_source
    assert "fleet_backfill_packets import" in source_planning_source
    assert "fleet_backfill_serialization import line_protocol" in influx_source
    assert not hasattr(fleet_backfill_planning, "ChirpStackTarget")
    assert not hasattr(fleet_backfill_planning, "SourcePacket")
    assert not hasattr(fleet_backfill_planning, "SourceValue")
    assert not hasattr(fleet_backfill_planning, "build_packets")
    assert not hasattr(fleet_backfill_planning, "line_protocol")
    assert not hasattr(fleet_backfill_execution, "FleetBackfillSettings")
    assert fleet_backfill_contracts.__all__ == [
        "FleetBackfillSettings",
        "validated_backfill_window",
    ]
    assert fleet_backfill_execution.__all__ == ["execute_fleet_backfill"]
    assert fleet_backfill_reconciliation.__all__ == [
        "FULL_HISTORY_DEVICES",
        "missing_planned_points",
        "read_fleet_frame_times",
        "read_fleet_payload_presence",
    ]
    assert fleet_backfill_source_planning.__all__ == ["plan_source_points"]
    assert fleet_backfill_reporting.__all__ == [
        "build_fleet_backfill_report",
        "measurement_counts",
    ]
