"""Fleet backfill live execution, replay admission, and owner-boundary regressions."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from dashboard.chirpstack import client as chirpstack_client
from dashboard.influxdb import (
    fleet_backfill_contracts,
    fleet_backfill_execution,
    fleet_backfill_planning,
    fleet_backfill_reconciliation,
    fleet_backfill_reporting,
    fleet_backfill_source_planning,
    fleet_backfill_sources,
)
from dashboard.influxdb.fleet_backfill_contracts import FleetBackfillSettings
from dashboard.influxdb.fleet_backfill_execution import execute_fleet_backfill
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourceValue,
)
from dashboard.influxdb.fleet_backfill_planning import PlannedPoint

TARGET = ChirpStackTarget("soil-app", "soil-1", "a840410000000001")


def test_fleet_reconciliation_shares_required_influx_read_windows() -> None:
    """Select ordinary and exceptional full-history windows once for both readers."""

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
        replay_existing=False,
    )

    assert list(
        fleet_backfill_reconciliation._fleet_history_windows(
            settings,
            start_ms=100,
            end_ms=200,
        )
    ) == [(None, 100, 200), ("EM300-DI", 0, 200)]
    assert list(
        fleet_backfill_reconciliation._fleet_history_windows(
            replace(settings, device_names=("soil-1", "EM300-DI")),
            start_ms=100,
            end_ms=200,
        )
    ) == [("soil-1", 100, 200), ("EM300-DI", 0, 200)]


def test_fleet_discovery_reuses_shared_chirpstack_device_traversal(
    monkeypatch: Any,
) -> None:
    """Project shared tenant-device reads without rebuilding gRPC transport."""

    settings = chirpstack_client.ChirpStackSettings(
        "http://chirpstack:8080",
        "key",
        "tenant",
    )
    traversal = Mock(
        return_value=[
            (
                SimpleNamespace(name="weather-app"),
                SimpleNamespace(name="weather-2", dev_eui="a840410000000002"),
            ),
            (
                SimpleNamespace(name="soil-app"),
                SimpleNamespace(name="soil-1", dev_eui="a840410000000001"),
            ),
        ]
    )
    client_factory = Mock(return_value=SimpleNamespace(application_device_items=traversal))
    monkeypatch.setattr(chirpstack_client, "ChirpStackDeviceClient", client_factory)

    targets = fleet_backfill_sources.discover_chirpstack_targets(settings)

    assert targets == [
        TARGET,
        ChirpStackTarget("weather-app", "weather-2", "a840410000000002"),
    ]
    client_factory.assert_called_once_with(settings)
    traversal.assert_called_once_with()
    source = Path(fleet_backfill_sources.__file__).read_text(encoding="utf-8")
    module_imports = source.partition("def discover_chirpstack_targets")[0]
    assert "ChirpStackDeviceClient" not in module_imports
    assert "grpc.insecure_channel" not in source
    assert "ApplicationServiceStub" not in source
    assert "DeviceServiceStub" not in source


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
    write_options: dict[str, object] = {}

    def write_points(*args: object, **kwargs: object) -> list[int]:
        write_options.update(kwargs)
        return [204]

    monkeypatch.setattr(fleet_backfill_execution, "write_points", write_points)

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
    assert report["group_writes_by_day"] is True
    assert write_options == {"group_by_day": True}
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
    assert reconciliation_source.count("_fleet_history_windows(") == 3
    assert "def missing_planned_points(" in reconciliation_source
    assert "def build_fleet_backfill_report(" in reporting_source
    assert "def measurement_counts(" not in reporting_source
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
    assert not hasattr(fleet_backfill_planning, "parse_timestamp")
    assert not hasattr(fleet_backfill_planning, "flux_timestamp")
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
    assert fleet_backfill_reporting.__all__ == ["build_fleet_backfill_report"]
    assert not hasattr(fleet_backfill_reporting, "measurement_counts")
    assert fleet_backfill_planning.__all__ == [
        "PlannedPoint",
        "nearest_frame_timestamp",
        "plan_missing_points",
    ]
