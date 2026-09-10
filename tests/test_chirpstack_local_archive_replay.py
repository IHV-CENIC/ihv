"""Validate ChirpStack archive replay payload rendering, delivery, and disabled state."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any, Mapping, cast

import pytest

from dashboard.chirpstack.local_archive import delivery_sinks, replay, schema as archive_schema
from dashboard.chirpstack.local_archive.delivery_contracts import DeviceIntegrations
from dashboard.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)
from dashboard.chirpstack.local_archive.replay import ReplaySettings
from dashboard.http_transport import HttpResponse
from tests.chirpstack_local_archive_support import event_payload, replay_item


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

    assert initialized == ["postgresql://archive"]
    assert integrations.snapshotted is True
    assert result == {
        "enabled": False,
        "claimed": 0,
        "configuration_snapshots_refreshed": 27,
        "configuration_snapshots": 27,
    }
