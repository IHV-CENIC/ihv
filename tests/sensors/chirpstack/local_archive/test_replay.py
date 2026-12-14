"""Validate ChirpStack archive replay payload rendering, delivery, and disabled state."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any, Mapping, cast
from unittest.mock import MagicMock, Mock

import pytest

from sensors.chirpstack.local_archive import delivery_sinks, replay, schema as archive_schema
from sensors.chirpstack.local_archive.delivery_contracts import DeviceIntegrations
from sensors.chirpstack.local_archive.delivery_repository import ArchiveDeliveryRepository
from sensors.chirpstack.local_archive import postgres_connection
from sensors.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)
from sensors.chirpstack.local_archive.replay import ReplaySettings
from sensors.transport.http_transport import HttpResponse
from tests.support.chirpstack_local_archive_support import (
    delivery_row,
    event_payload,
    replay_item,
)


def test_replay_payloads_use_original_timestamp_and_native_field_names() -> None:
    """Replay each sink payload with the original timestamp and the native field names."""

    item = replay_item()

    assert thingsboard_attributes(item)["block"] == "Block 1"
    telemetry = thingsboard_telemetry(item)
    assert telemetry == [
        {
            "ts": 1_787_205_662_123,
            "values": {
                "data_BatV": 3.42,
                "data_flags_0": True,
                "data_flags_1": "ok",
                "data_location_latitude": 38.5,
                "data_location_longitude": -122.9,
                "f_port": 2,
                "f_cnt": 9921,
                "dr": 3,
                "rssi": -91,
                "snr": 9.0,
            },
        }
    ]
    lines = influx_line_protocol(item).decode().splitlines()
    assert all(line.endswith(" 1787205662123456789") for line in lines)
    assert any(line.startswith("device_uplink,") and "f_cnt=9921i" in line for line in lines)
    assert any(line.startswith("device_frmpayload_data_BatV,") for line in lines)
    assert any(
        line.startswith("device_frmpayload_data_location_location,")
        and 'geohash="9qbe52dyy2jv"' in line
        for line in lines
    )


@pytest.mark.parametrize(
    ("profile_name", "device_name"),
    [
        ("SE01-LS", "SE01-LS-1"),
        ("SDI-12-LS", "SDI-12-LS-US915-4"),
        ("SDI-12-LS-Apogee", "SDI-12-LS-US915-6"),
    ],
)
def test_dragino_history_stays_in_archive_until_timestamp_admission(
    profile_name: str, device_name: str
) -> None:
    """Send packet metadata, but never write history at its receive time."""

    item = replace(
        replay_item(),
        device_profile_name=profile_name,
        device_name=device_name,
        f_port=3,
        object={
            "history": [{"timestamp_ms": 1_747_270_510_000, "values": {"water_SOIL": 13.8}}]
        },
    )

    values = thingsboard_telemetry(item)[0]["values"]
    assert values["f_port"] == 3
    assert "data_history_0_values_water_SOIL" not in values
    assert not any(key.startswith("data_") for key in values)
    lines = influx_line_protocol(item).decode().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("device_uplink,")


def test_other_history_payloads_keep_existing_sink_behavior() -> None:
    """Limit the receive-time guard to the reviewed Dragino profiles."""

    item = replace(
        replay_item(),
        device_profile_name="EM500-CO2",
        f_port=85,
        object={"history": [{"timestamp": 123, "co2": 500}]},
    )

    assert thingsboard_telemetry(item)[0]["values"]["data_history_0_co2"] == 500.0
    assert b"device_frmpayload_data_history_0_co2" in influx_line_protocol(item)


def test_dragino_history_guard_uses_device_when_profile_name_is_missing() -> None:
    """Keep a configured node safe if its archived profile name is absent."""

    item = replace(
        replay_item(),
        device_profile_name="",
        device_name="SE01-LS-4",
        f_port=3,
        object={"history": [{"timestamp_ms": 1_000, "values": {"water_SOIL": 13.8}}]},
    )

    assert not any(key.startswith("data_") for key in thingsboard_telemetry(item)[0]["values"])
    assert len(influx_line_protocol(item).decode().splitlines()) == 1


def test_replay_omits_unavailable_radio_metadata_without_dropping_payload() -> None:
    """Leave missing radio metadata out of both sinks and keep the decoded payload."""

    item = replace(replay_item(), rx_info=({},), tx_info={})

    telemetry = thingsboard_telemetry(item)[0]["values"]
    assert "rssi" not in telemetry
    assert "snr" not in telemetry
    assert telemetry["f_cnt"] == 9921
    lines = influx_line_protocol(item).decode().splitlines()
    uplink = next(line for line in lines if line.startswith("device_uplink,"))
    assert "frequency=" not in uplink
    assert "rssi=" not in uplink
    assert "snr=" not in uplink
    assert "f_cnt=9921i" in uplink


def test_replay_finite_numbers_preserve_zero_coordinates_and_radio_values() -> None:
    """Keep valid zero values while rejecting boolean and non-finite receiver evidence."""

    item = replace(
        replay_item(),
        object={"location": {"latitude": 0, "longitude": 0}},
        rx_info=(
            {"rssi": False, "snr": float("nan")},
            {"rssi": 0, "snr": 0.0},
        ),
        tx_info={"frequency": 0},
    )

    telemetry = thingsboard_telemetry(item)[0]["values"]
    assert telemetry["rssi"] == 0
    assert telemetry["snr"] == 0.0
    lines = influx_line_protocol(item).decode().splitlines()
    assert any(
        line.startswith("device_frmpayload_data_location_location,")
        and "latitude=0.0" in line
        and "longitude=0.0" in line
        for line in lines
    )
    uplink = next(line for line in lines if line.startswith("device_uplink,"))
    assert "frequency=0" in uplink


def test_replay_uses_existing_sink_configuration_and_exact_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deliver to each sink with its stored configuration and the exact archived event."""

    requests: list[tuple[str, bytes, dict[str, str], int]] = []

    def post_bytes(
        url: str,
        *,
        payload: bytes,
        headers: Mapping[str, str],
        timeout_seconds: int,
    ) -> HttpResponse:
        requests.append((url, payload, dict(headers), timeout_seconds))
        return HttpResponse(204, b"")

    monkeypatch.setattr(delivery_sinks.http_transport, "post_bytes", post_bytes)
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "device-token"},
        configurations={
            "THINGS_BOARD": {"server": "https://thingsboard.example"},
            "INFLUX_DB": {
                "endpoint": "https://influx.example/api/v2/write",
                "token": "influx-token",
                "organization": "IHV",
                "bucket": "ihv",
            },
            "HTTP": {
                "event_endpoint_url": "https://map.example/chirpstack-integration",
                "headers": {"Authorization": "Bearer sensor-token"},
            },
        },
    )

    stored_checks = iter([False, True])
    monkeypatch.setattr(
        delivery_sinks.thingsboard_verification,
        "is_stored",
        lambda *args, **kwargs: next(stored_checks),
    )
    assert (
        delivery_sinks.deliver(
            replace(replay_item(), sink="thingsboard"),
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )
        == 204
    )
    assert json.loads(requests[0][1]) == thingsboard_attributes(replay_item())
    assert json.loads(requests[1][1]) == thingsboard_telemetry(replay_item())
    assert requests[0][2] == {
        "Content-Type": "application/json",
        "User-Agent": "ihv-chirpstack-local-replay/1",
    }
    assert requests[0][3] == 20
    assert (
        delivery_sinks.deliver(
            replace(replay_item(), sink="influxdb"),
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
        )
        == 204
    )
    assert "precision=ns" in requests[2][0]
    assert requests[2][1].decode().endswith(" 1787205662123456789\n")
    assert requests[2][2] == {
        "Authorization": "Token influx-token",
        "Content-Type": "text/plain; charset=utf-8",
        "User-Agent": "ihv-chirpstack-local-replay/1",
    }
    assert (
        delivery_sinks.deliver(
            replace(replay_item(), sink="postgres_http"),
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
        )
        == 204
    )
    assert json.loads(requests[3][1]) == event_payload()
    assert requests[3][2] == {
        "Authorization": "Bearer sensor-token",
        "Content-Type": "application/json",
        "User-Agent": "ihv-chirpstack-local-replay/1",
    }


def test_replay_sanitizes_both_rendered_fields_and_exact_postgres_envelope() -> None:
    """Apply one cleaned object to ThingsBoard, InfluxDB, and exact HTTP replay."""

    item = replay_item()
    exact_payload = dict(item.exact_payload or {})
    exact_payload["object"] = {"BatV": 7.2, "data_sum": "valid"}
    unsafe = replace(
        item,
        device_name="SDI-12-LS-US915-2",
        object={"BatV": 7.2, "data_sum": "valid"},
        exact_payload=exact_payload,
    )

    sanitized = delivery_sinks._sanitized_item(unsafe)

    assert sanitized.object == {"data_sum": "valid"}
    assert sanitized.event_payload()["object"] == {"data_sum": "valid"}
    assert "device_frmpayload_data_BatV" not in influx_line_protocol(sanitized).decode()
    assert thingsboard_telemetry(sanitized)[0]["values"]["data_data_sum"] == "valid"


class _DisabledReplayRepository:
    def summary(self) -> dict[str, int]:
        return {"configuration_snapshots": 27}


class _DisabledIntegrationRepository:
    def __init__(self) -> None:
        self.snapshotted = False

    def snapshot_integrations(self) -> int:
        self.snapshotted = True
        return 27


def test_disabled_replay_snapshots_configuration_without_claiming_or_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refresh the sink configuration snapshots while replay is off, and claim nothing."""

    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
        }
    )
    repository = _DisabledReplayRepository()
    integrations = _DisabledIntegrationRepository()
    initialized: list[str] = []
    monkeypatch.setattr(
        archive_schema,
        "initialize_archive_database",
        initialized.append,
    )

    result = replay.run_once(
        settings,
        cast(Any, repository),
        cast(Any, integrations),
    )

    assert initialized == []
    assert integrations.snapshotted is True
    assert result == {
        "enabled": False,
        "configuration_snapshots_refreshed": 27,
        "batch": {"claimed": 0, "delivered": 0, "failed": 0, "blocked": 0},
        "ledger": {"configuration_snapshots": 27},
    }


def _selection_repository(
    monkeypatch: pytest.MonkeyPatch,
    queues: dict[str, int | None],
    claims: list[str],
) -> ArchiveDeliveryRepository:
    """Model due SQL rows while exercising the real delivery owner's selection state."""

    cursor = MagicMock()
    rows: list[tuple[Any, ...]] = []

    def execute(statement: str, parameters: Any = None) -> None:
        if "for update of delivery skip locked" not in statement:
            return
        assert (
            "order by array_position(%s::text[], delivery.sink), "
            "delivery.attempt_count > 0, event.time"
        ) in " ".join(statement.split())
        selected, preferred, limit = parameters
        assert limit == 1
        assert set(selected) == set(preferred)
        rows.clear()
        for sink in preferred:
            remaining = queues.get(sink, 0)
            if remaining == 0:
                continue
            if remaining is not None:
                queues[sink] = remaining - 1
            row = list(delivery_row(exact_payload=event_payload(), exact_time_ns=None))
            row[1] = sink
            rows.append(tuple(row))
            claims.append(sink)
            break

    cursor.execute.side_effect = execute
    cursor.__iter__.side_effect = lambda: iter(rows)
    cursor.fetchone.return_value = (7,)
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(postgres_connection, "open_postgres_connection", lambda _: connection)
    repository = ArchiveDeliveryRepository("archive-dsn")
    monkeypatch.setattr(repository, "summary", lambda: {})
    monkeypatch.setattr(repository, "mark_delivered", Mock())
    monkeypatch.setattr(repository, "mark_failed", Mock())
    return repository


@pytest.mark.parametrize("batch_size", [1, 2, 9])
def test_failed_sink_cannot_starve_healthy_sinks_in_a_bounded_batch(
    monkeypatch: pytest.MonkeyPatch,
    batch_size: int,
) -> None:
    """Retry an older failed sink while still delivering both healthy sink queues."""

    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
            "ARCHIVE_REPLAY_ENABLED": "true",
            "ARCHIVE_REPLAY_SINKS": "postgres_http,thingsboard,influxdb",
            "ARCHIVE_REPLAY_BATCH_SIZE": str(batch_size),
        }
    )
    integrations = Mock()
    integrations.snapshot_integrations.return_value = 1
    claims: list[str] = []
    repository = _selection_repository(
        monkeypatch, {sink: None for sink in settings.sinks}, claims
    )

    def deliver(item: Any, *_args: Any, **_kwargs: Any) -> int:
        if item.sink == "postgres_http":
            raise RuntimeError("Map writer unavailable")
        return 204

    monkeypatch.setattr(delivery_sinks, "deliver", deliver)

    batches = [replay.run_once(settings, repository, integrations) for _ in range(6)]
    assert all(result["batch"]["claimed"] == batch_size for result in batches)
    assert claims == ["postgres_http", "thingsboard", "influxdb"] * (len(claims) // 3)
    assert sum(result["batch"]["failed"] for result in batches) == len(claims) // 3
    assert sum(result["batch"]["delivered"] for result in batches) == len(claims) * 2 // 3


def test_empty_sink_does_not_waste_delivery_budget_or_loop_forever(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drain the selected sink without claiming from excluded sinks."""

    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
            "ARCHIVE_REPLAY_ENABLED": "true",
            "ARCHIVE_REPLAY_SINKS": "thingsboard,influxdb",
            "ARCHIVE_REPLAY_BATCH_SIZE": "5",
        }
    )
    integrations = Mock()
    integrations.snapshot_integrations.return_value = 1
    claims: list[str] = []
    repository = _selection_repository(monkeypatch, {"influxdb": 3}, claims)
    monkeypatch.setattr(delivery_sinks, "deliver", lambda *_args, **_kwargs: 204)

    result = replay.run_once(settings, repository, integrations)

    assert result["batch"]["claimed"] == result["batch"]["delivered"] == 3
    assert result["batch"]["failed"] == 0
    assert claims == ["influxdb"] * 3


@pytest.mark.parametrize("enabled", [False, True])
def test_replay_reports_batch_outcomes_separately_from_real_ledger_summary(
    monkeypatch: pytest.MonkeyPatch, enabled: bool
) -> None:
    """Cumulative summary keys cannot replace the batch's delivery outcomes."""

    summary_cursor = MagicMock()
    summary_cursor.fetchone.return_value = (1000, 1200, 250, 11, 2, 850, 70, 800, 50, 0, 0, 27)
    summary_connection = MagicMock()
    summary_connection.__enter__.return_value = summary_connection
    summary_connection.cursor.return_value.__enter__.return_value = summary_cursor
    monkeypatch.setattr(
        postgres_connection, "open_postgres_connection", lambda _: summary_connection
    )
    ledger = ArchiveDeliveryRepository("archive-dsn").summary()
    assert ledger["delivered"] == 850 and ledger["blocked"] == 70

    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
            "ARCHIVE_REPLAY_ENABLED": str(enabled).lower(),
            "ARCHIVE_REPLAY_SINKS": "postgres_http,thingsboard,influxdb",
            "ARCHIVE_REPLAY_BATCH_SIZE": "3",
        }
    )
    claims: list[str] = []
    repository = _selection_repository(monkeypatch, dict.fromkeys(settings.sinks, 1), claims)
    summary = Mock(return_value=ledger)
    monkeypatch.setattr(repository, "summary", summary)
    integrations = Mock()
    integrations.snapshot_integrations.return_value = 2

    def deliver(item: Any, *_args: Any, **_kwargs: Any) -> int:
        if item.sink == "postgres_http":
            raise OSError("transport unavailable")
        if item.sink == "thingsboard":
            raise delivery_sinks.MissingSinkConfiguration("missing configuration")
        return 204

    monkeypatch.setattr(delivery_sinks, "deliver", deliver)
    result = replay.run_once(settings, repository, integrations)

    assert result["batch"] == (
        {"claimed": 3, "delivered": 1, "failed": 1, "blocked": 1}
        if enabled
        else {"claimed": 0, "delivered": 0, "failed": 0, "blocked": 0}
    )
    assert result["ledger"] == ledger
    assert set(result) == {"enabled", "configuration_snapshots_refreshed", "batch", "ledger"}
    assert result["batch"]["claimed"] == (3 if enabled else 0)
    assert result["configuration_snapshots_refreshed"] == 2
    summary.assert_called_once_with()
    assert len(claims) == (3 if enabled else 0)
    if enabled:
        assert result["batch"]["failed"] == 1
        assert repository.mark_delivered.call_count == 1
        assert repository.mark_failed.call_count == 2
    else:
        repository.mark_delivered.assert_not_called()
        repository.mark_failed.assert_not_called()
