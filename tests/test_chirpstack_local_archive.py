"""Validate durable local ChirpStack archive and replay contracts."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import tomllib
from typing import Any, Mapping, cast
from uuid import UUID

import pytest

from dashboard.chirpstack.local_archive import contracts as archive_contracts
from dashboard.chirpstack.local_archive import cutover as archive_cutover
from dashboard.chirpstack.local_archive import delivery_sinks
from dashboard.chirpstack.local_archive import delivery_repository
from dashboard.chirpstack.local_archive.config_edit import (
    patch_chirpstack_config,
    patch_gateway_bridge_config,
    patch_mosquitto_config,
)
from dashboard.chirpstack.local_archive.cutover import (
    parse_cutoff,
    set_replay_enabled,
    validate_integration_rows,
)
from dashboard.chirpstack.local_archive.contracts import (
    application_event,
    gateway_event,
)
from dashboard.chirpstack.local_archive import delivery_contracts
from dashboard.chirpstack.local_archive import integration_repository
from dashboard.chirpstack.local_archive.delivery_contracts import (
    DeviceIntegrations,
    ReplayItem,
    device_integrations_from_row,
    integration_snapshots_from_rows,
    replay_item_from_row,
)
from dashboard.chirpstack.local_archive.mqtt_archive import (
    MqttArchiveSettings,
    archive_message,
)
from dashboard.chirpstack.local_archive import replay
from dashboard.chirpstack.local_archive import install as archive_install
from dashboard.chirpstack.local_archive import installation_config
from dashboard.chirpstack.local_archive import installation_runtime
from dashboard.chirpstack.local_archive.installation_config import (
    CORE_GRANTS_SQL,
    InstallationPaths,
    environment_text,
    postgres_role_sql,
)
from dashboard.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)
from dashboard.http_transport import HttpResponse
from dashboard.chirpstack.local_archive.replay import ReplaySettings
from dashboard.chirpstack.local_archive import postgres_connection
from dashboard.chirpstack.local_archive import receipt_repository
from dashboard.chirpstack.local_archive import schema as archive_schema
from dashboard.chirpstack.local_archive.schema import initialize_archive_schema


REPO_ROOT = Path(__file__).resolve().parents[1]
EVENT_ID = UUID("30270303-19fc-49fc-99a0-0d0d09374a1c")
APPLICATION_ID = UUID("a511c18f-3f42-448d-894e-ebd34ded80de")


def _event_payload() -> dict[str, Any]:
    return {
        "deduplicationId": str(EVENT_ID),
        "time": "2026-08-20T06:01:02.123456789Z",
        "deviceInfo": {
            "tenantId": "7161e400-2e8f-4b5f-9b04-9481f09ddcbb",
            "tenantName": "IHV",
            "applicationId": str(APPLICATION_ID),
            "applicationName": "SDI-12-LS",
            "deviceProfileId": "c5618790-7705-475f-a5ea-5e87816e90ee",
            "deviceProfileName": "SDI-12",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "A8404111F05C5EF9",
            "tags": {"block": "Block 1"},
        },
        "devAddr": "01a2b3c4",
        "adr": True,
        "dr": 3,
        "fCnt": 9921,
        "fPort": 2,
        "confirmed": False,
        "data": "AQID",
        "object": {
            "BatV": 3.42,
            "flags": [True, "ok"],
            "location": {"latitude": 38.5, "longitude": -122.9},
        },
        "rxInfo": [{"rssi": -91, "snr": 8.5}, {"rssi": -96, "snr": 9.0}],
        "txInfo": {"frequency": 902500000},
    }


def _replay_item() -> ReplayItem:
    payload = _event_payload()
    info = payload["deviceInfo"]
    return ReplayItem(
        deduplication_id=EVENT_ID,
        sink="influxdb",
        attempt_id=7,
        attempt_count=1,
        event_time=datetime(2026, 8, 20, 6, 1, 2, 123456, tzinfo=timezone.utc),
        event_time_ns=1_787_205_662_123_456_789,
        tenant_id=UUID(info["tenantId"]),
        tenant_name=info["tenantName"],
        application_id=APPLICATION_ID,
        application_name=info["applicationName"],
        device_profile_id=UUID(info["deviceProfileId"]),
        device_profile_name=info["deviceProfileName"],
        device_name=info["deviceName"],
        dev_eui=info["devEui"].lower(),
        tags=info["tags"],
        dev_addr=payload["devAddr"],
        adr=payload["adr"],
        dr=payload["dr"],
        f_cnt=payload["fCnt"],
        f_port=payload["fPort"],
        confirmed=payload["confirmed"],
        data=b"\x01\x02\x03",
        object=payload["object"],
        rx_info=tuple(payload["rxInfo"]),
        tx_info=payload["txInfo"],
        exact_payload=payload,
    )


def _delivery_row(
    *,
    exact_payload: Mapping[str, Any] | None,
    exact_time_ns: int | None,
) -> tuple[Any, ...]:
    item = _replay_item()
    return (
        item.deduplication_id,
        item.sink,
        0,
        item.event_time,
        item.tenant_id,
        item.tenant_name,
        item.application_id,
        item.application_name,
        item.device_profile_id,
        item.device_profile_name,
        item.device_name,
        item.dev_eui,
        item.tags,
        item.dev_addr,
        item.adr,
        item.dr,
        item.f_cnt,
        item.f_port,
        item.confirmed,
        item.data,
        item.object,
        item.rx_info,
        item.tx_info,
        exact_time_ns,
        exact_payload,
    )


def test_delivery_contract_factories_preserve_exact_and_fallback_payloads() -> None:
    exact = replay_item_from_row(
        _delivery_row(
            exact_payload=_event_payload(),
            exact_time_ns=1_787_205_662_123_456_789,
        ),
        attempt_id=7,
        attempt_count=1,
    )
    fallback = replay_item_from_row(
        _delivery_row(exact_payload=None, exact_time_ns=None),
        attempt_id=8,
        attempt_count=2,
    )

    assert exact == _replay_item()
    assert exact.event_payload() == _event_payload()
    assert fallback.attempt_id == 8
    assert fallback.attempt_count == 2
    assert fallback.event_time_ns == 1_787_205_662_123_456_000
    assert fallback.event_payload()["data"] == "AQID"


def test_delivery_contract_factories_group_and_unwrap_sink_configuration() -> None:
    snapshots = integration_snapshots_from_rows(
        (
            (
                "A8404111F05C5EF9",
                APPLICATION_ID,
                {"ThingsBoardAccessToken": 123},
                "THINGS_BOARD",
                {"configuration": {"server": "https://thingsboard.example"}},
            ),
            (
                "A8404111F05C5EF9",
                APPLICATION_ID,
                {"ThingsBoardAccessToken": 123},
                "HTTP",
                {"endpoint": "https://map.example"},
            ),
        )
    )
    integrations = device_integrations_from_row(
        (snapshots["a8404111f05c5ef9"][1], snapshots["a8404111f05c5ef9"][2])
    )

    assert integrations.variables == {"ThingsBoardAccessToken": "123"}
    assert integrations.configurations["THINGS_BOARD"] == {
        "server": "https://thingsboard.example"
    }
    assert integrations.configurations["HTTP"] == {"endpoint": "https://map.example"}
    assert delivery_repository.__all__ == ["ArchiveDeliveryRepository"]
    assert delivery_sinks.__all__ == [
        "MissingSinkConfiguration",
        "deliver",
    ]
    assert receipt_repository.__all__ == ["ArchiveReceiptRepository"]
    assert not hasattr(
        delivery_repository.ArchiveDeliveryRepository, "record_application_event"
    )
    assert not hasattr(delivery_repository.ArchiveDeliveryRepository, "record_gateway_event")
    assert not hasattr(receipt_repository.ArchiveReceiptRepository, "claim_deliveries")
    assert not hasattr(receipt_repository.ArchiveReceiptRepository, "mark_delivered")
    assert replay.__all__ == ["ReplaySettings", "run_once"]
    assert not hasattr(replay, "HttpResult")
    assert not hasattr(replay, "MissingSinkConfiguration")
    assert not hasattr(replay, "deliver")
    assert not (REPO_ROOT / "dashboard/chirpstack/local_archive/repository.py").exists()
    assert integration_repository.__all__ == ["ArchiveIntegrationRepository"]
    assert postgres_connection.__all__ == ["open_postgres_connection"]
    assert archive_schema.__all__ == [
        "SCHEMA",
        "SINKS",
        "initialize_archive_database",
        "initialize_archive_schema",
    ]
    for retired_name in (
        "backup_integrations",
        "delete_integrations",
        "read_integrations",
        "restore_integrations",
    ):
        assert not hasattr(archive_cutover, retired_name)
    assert delivery_contracts.__all__ == [
        "DeviceIntegrations",
        "ReplayItem",
        "device_integrations_from_row",
        "integration_snapshots_from_rows",
        "replay_item_from_row",
    ]


def test_application_archive_preserves_exact_event_and_nanosecond_identity() -> None:
    raw = json.dumps(_event_payload(), separators=(",", ":")).encode()
    topic = f"application/{APPLICATION_ID}/device/a8404111f05c5ef9/event/up"

    event = application_event(topic, raw)

    assert event is not None
    assert event.deduplication_id == EVENT_ID
    assert event.event_time_ns == 1_787_205_662_123_456_789
    assert event.raw_payload == raw
    assert len(event.payload_sha256) == 64
    assert not hasattr(archive_contracts, "parse_rfc3339_ns")
    assert not hasattr(archive_contracts, "_required_text")


def test_application_archive_rejects_topic_payload_identity_disagreement() -> None:
    raw = json.dumps(_event_payload()).encode()
    topic = f"application/{APPLICATION_ID}/device/0000000000000000/event/up"

    with pytest.raises(ValueError, match="DevEUI differs"):
        application_event(topic, raw)


def test_gateway_archive_keeps_protobuf_opaque() -> None:
    raw = b"\x0a\x03\x01\x02\x03"

    event = gateway_event("us915_0/gateway/aabbccddeeff0011/event/up", raw)

    assert event is not None
    assert event.gateway_id == "aabbccddeeff0011"
    assert event.raw_payload == raw


class _ArchiveRecorder:
    def __init__(self) -> None:
        self.application: list[object] = []
        self.gateway: list[object] = []

    def record_application_event(self, event: object, **metadata: object) -> None:
        self.application.append((event, metadata))

    def record_gateway_event(self, event: object, **metadata: object) -> None:
        self.gateway.append((event, metadata))


def test_mqtt_archive_dispatches_both_receipt_levels() -> None:
    recorder = _ArchiveRecorder()
    raw = json.dumps(_event_payload()).encode()
    topic = f"application/{APPLICATION_ID}/device/a8404111f05c5ef9/event/up"

    assert (
        archive_message(
            cast(Any, recorder),
            topic=topic,
            payload=raw,
            message_id=12,
            qos=1,
            retain=False,
            duplicate=False,
        )
        == "application_up"
    )
    assert (
        archive_message(
            cast(Any, recorder),
            topic="us915_0/gateway/aabbccddeeff0011/event/up",
            payload=b"protobuf",
            message_id=13,
            qos=1,
            retain=False,
            duplicate=False,
        )
        == "gateway_event"
    )
    assert len(recorder.application) == len(recorder.gateway) == 1
    gateway_metadata = cast(tuple[object, dict[str, object]], recorder.gateway[0])[1]
    assert gateway_metadata["message_id"] == 13


class _SchemaCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)


def test_schema_owns_exact_mqtt_payloads_gateway_frames_and_delivery_attempts() -> None:
    cursor = _SchemaCursor()

    initialize_archive_schema(cursor)
    source = "\n".join(cursor.queries).lower()

    assert "create table if not exists ihv_archive.application_events" in source
    assert "event_time_ns bigint not null" in source
    assert "raw_payload bytea not null" in source
    assert "create table if not exists ihv_archive.gateway_frames" in source
    assert "mqtt_message_id integer not null" in source
    assert "unique (mqtt_topic, payload_sha256)" not in source
    assert "create table if not exists ihv_archive.deliveries" in source
    assert "create table if not exists ihv_archive.sink_configurations" in source
    assert "create table if not exists ihv_archive.delivery_attempts" in source
    assert "create table if not exists ihv_archive.integration_cutover_backups" in source
    assert "delivery_mode text" in source
    assert "verified_at timestamptz" in source
    assert "after insert on public.event_up" in source
    for sink in ("thingsboard", "influxdb", "postgres_http"):
        assert sink in source


def test_replay_payloads_use_original_timestamp_and_native_field_names() -> None:
    item = _replay_item()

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
    item = replace(_replay_item(), rx_info=({},), tx_info={})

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
        _replay_item(),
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


def test_config_edits_are_idempotent_and_keep_replay_disabled_by_default() -> None:
    source = """
[integration]
  enabled=[
    "mqtt",
  ]

  [integration.mqtt]
    qos=0
    clean_session=true
    client_id=""
    server="tcp://mosquitto:1883/"
""".lstrip()

    patched = patch_chirpstack_config(source)

    assert patch_chirpstack_config(patched) == patched
    parsed = tomllib.loads(patched.replace("$LOCAL_ARCHIVE_POSTGRES_PASSWORD", "secret"))
    assert parsed["integration"]["enabled"] == ["mqtt", "postgresql"]
    assert parsed["integration"]["mqtt"]["qos"] == 1
    assert parsed["integration"]["mqtt"]["clean_session"] is False
    assert parsed["integration"]["postgresql"]["dsn"].endswith(
        "/chirpstack_integration?sslmode=disable"
    )
    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
        }
    )
    assert settings.enabled is False


def test_mosquitto_config_enables_one_persistent_queue_contract() -> None:
    source = "listener 1883\nallow_anonymous true\npersistence false\n"

    patched = patch_mosquitto_config(source)

    assert patch_mosquitto_config(patched) == patched
    assert patched.count("persistence true") == 1
    assert patched.count("persistence_location /mosquitto/data/") == 1
    assert "max_queued_messages 1000000" in patched
    assert "queue_qos0_messages true" in patched
    assert "upgrade_outgoing_qos true" in patched
    assert patched.count("connection ihv-local-archive") == 1
    assert "address mosquitto-archive:1883" in patched
    assert "topic application/+/device/+/event/up out 1" in patched
    assert "topic +/gateway/+/event/up out 1" in patched
    assert "cleansession false" in patched


def test_gateway_bridge_config_explicitly_owns_qos_and_persistent_identity() -> None:
    source = """
[integration.mqtt.auth.generic]
servers=["tcp://mosquitto:1883"]
""".lstrip()

    patched = patch_gateway_bridge_config(source, client_id="ihv-gateway-udp")

    assert patch_gateway_bridge_config(patched, client_id="ihv-gateway-udp") == patched
    generic = tomllib.loads(patched)["integration"]["mqtt"]["auth"]["generic"]
    assert generic["qos"] == 1
    assert generic["clean_session"] is False
    assert generic["client_id"] == "ihv-gateway-udp"
    with pytest.raises(ValueError, match="1-23"):
        patch_gateway_bridge_config(source, client_id="x" * 24)


def test_runtime_bundle_pins_dependencies_and_hardens_both_publishers() -> None:
    root = REPO_ROOT / "dashboard/chirpstack/local_archive"
    requirements = (root / "requirements.txt").read_text()
    compose = (root / "docker-compose.local-archive.yml").read_text()
    dockerfile = (root / "Dockerfile").read_text()
    dockerignore = (root / "Dockerfile.dockerignore").read_text()
    broker_dockerfile = (root / "Dockerfile.mosquitto-archive").read_text()
    archive_broker = (root / "mosquitto-archive.conf").read_text()

    assert "paho-mqtt==2.1.0" in requirements
    assert "psycopg2-binary==2.9.12" in requirements
    assert "chirpstack-local-archive:" in compose
    assert "chirpstack-local-replay:" in compose
    assert "mosquitto-archive:" in compose
    assert "INTEGRATION__MQTT__AUTH__GENERIC__QOS" not in compose
    assert "mosquittodata:/mosquitto/data" in compose
    assert "mosquittoarchivedata:/mosquitto/data" in compose
    assert "Dockerfile.mosquitto-archive" in compose
    assert "mosquitto-archive.conf:/mosquitto/config/mosquitto.conf" not in compose
    assert "eclipse-mosquitto:2@sha256:" in broker_dockerfile
    assert "COPY --chown=mosquitto:mosquitto mosquitto-archive.conf" in broker_dockerfile
    assert "persistence true" in archive_broker
    assert "queue_qos0_messages true" in archive_broker
    assert "listener 1883" in archive_broker
    assert "read_only: true" in compose
    assert "USER archiveworker" in dockerfile
    for dependency in (
        "dashboard/http_transport.py",
        "dashboard/chirpstack/sensor_telemetry_safety.py",
        "scripts/environment.py",
        "scripts/json_helpers.py",
        "scripts/numeric_values.py",
        "scripts/time_helpers.py",
    ):
        assert dependency in dockerfile
        assert f"!{dependency}" in dockerignore


def test_installer_uses_a_separate_database_and_leaves_replay_off() -> None:
    rendered = environment_text("abc123")
    role_sql = postgres_role_sql("abc123")

    assert "postgres/chirpstack_integration?sslmode=disable" in rendered
    assert "postgres/chirpstack?sslmode=disable" in rendered
    assert "ARCHIVE_REPLAY_ENABLED=false" in rendered
    assert "ARCHIVE_REPLAY_ENABLED=true" in environment_text("abc123", replay_enabled=True)
    assert "MQTT_HOST=mosquitto-archive" in rendered
    assert "create database chirpstack_integration" in role_sql
    assert "grant connect on database chirpstack" in role_sql
    assert "grant select (dev_eui, application_id, variables)" in CORE_GRANTS_SQL
    assert "created_at, updated_at, configuration" in CORE_GRANTS_SQL
    assert "device_keys" not in CORE_GRANTS_SQL
    assert archive_install.__all__ == ["install"]
    assert not hasattr(archive_install, "InstallationPaths")
    assert not hasattr(archive_install, "environment_text")
    assert (
        InstallationPaths.__module__
        == "dashboard.chirpstack.local_archive.installation_config"
    )
    assert installation_config.__all__ == [
        "CORE_GRANTS_SQL",
        "DEFAULT_BACKUP_ROOT",
        "DEFAULT_COMPOSE_DIR",
        "InstallationPaths",
        "environment_text",
        "postgres_role_sql",
    ]
    assert installation_runtime.__all__ == [
        "read_archive_status",
        "run_compose",
        "run_postgres_sql",
        "verify_gateway_qos_config",
        "wait_for_live_receipts",
        "wait_for_mqtt_bridge",
        "wait_for_mqtt_subscription",
    ]
    for name in (
        "_compose",
        "_run_psql",
        "_run",
        "_verify_gateway_qos_config",
        "_status",
        "_wait_for_live_receipts",
        "_wait_for_mqtt_bridge",
        "_wait_for_mqtt_subscription",
    ):
        assert not hasattr(archive_install, name)
    assert not hasattr(archive_cutover, "compose_command")
    assert not hasattr(archive_cutover, "run_compose")


class _CutoverDeliveryRepository:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.archive_dsn = "archive-dsn"

    def mark_verified_through(self, *, cutoff: datetime, expected_events: int) -> int:
        assert cutoff == datetime(2026, 8, 21, 5, 48, 57, tzinfo=timezone.utc)
        assert expected_events == 2
        self.calls.append("verify_delivery_boundary")
        return 6


class _CutoverIntegrationRepository:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.rows = [
            (f"application-{index}", kind, object(), object(), {})
            for kind in ("Http", "InfluxDb", "ThingsBoard")
            for index in range(2)
        ]

    def snapshot_integrations(self) -> int:
        self.calls.append("snapshot_integrations")
        return 2

    def read_direct_integrations(self, kinds: tuple[str, ...]) -> list[tuple[Any, ...]]:
        assert kinds == archive_cutover.DIRECT_KINDS
        self.calls.append("read_direct_integrations")
        return self.rows

    def backup_direct_integrations(
        self,
        *,
        cutover_id: UUID,
        rows: list[tuple[Any, ...]],
    ) -> int:
        assert isinstance(cutover_id, UUID)
        assert rows == self.rows
        self.calls.append("backup_direct_integrations")
        return len(rows)

    def delete_direct_integrations(
        self,
        kinds: tuple[str, ...],
        *,
        expected_rows: int,
    ) -> int:
        assert kinds == archive_cutover.DIRECT_KINDS
        assert expected_rows == len(self.rows)
        self.calls.append("delete_direct_integrations")
        return expected_rows

    def restore_direct_integrations(self, *, cutover_id: UUID) -> int:
        assert isinstance(cutover_id, UUID)
        self.calls.append("restore_direct_integrations")
        return len(self.rows)


def test_database_cutover_uses_separate_ledger_and_integration_owners(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    repository = _CutoverDeliveryRepository(calls)
    integrations = _CutoverIntegrationRepository(calls)
    cutoff = datetime(2026, 8, 21, 5, 48, 57, tzinfo=timezone.utc)
    monkeypatch.setattr(
        archive_schema,
        "initialize_archive_database",
        lambda dsn: calls.append("initialize_archive") if dsn == "archive-dsn" else None,
    )

    report = archive_cutover.apply_database_cutover(
        cast(Any, repository),
        cast(Any, integrations),
        cutoff=cutoff,
        expected_events=2,
        expected_per_kind=2,
    )

    assert calls == [
        "initialize_archive",
        "snapshot_integrations",
        "read_direct_integrations",
        "backup_direct_integrations",
        "verify_delivery_boundary",
        "delete_direct_integrations",
    ]
    assert report["verified_deliveries"] == 6
    assert report["configuration_snapshots_refreshed"] == 2
    assert report["direct_integrations_backed_up"] == 6
    assert report["direct_integrations_removed"] == 6
    assert report["credentials_in_report"] is False

    cutover_id = UUID(str(report["cutover_id"]))
    rollback = archive_cutover.rollback_database_cutover(
        cast(Any, integrations),
        cutover_id=cutover_id,
    )
    assert calls[-1] == "restore_direct_integrations"
    assert rollback["direct_integrations_restored"] == 6


def test_cutover_requires_complete_integrations_and_owner_only_replay_switch(
    tmp_path: Path,
) -> None:
    rows = [
        (f"application-{index}", kind, object(), object(), {})
        for kind in ("Http", "InfluxDb", "ThingsBoard")
        for index in range(2)
    ]
    assert validate_integration_rows(rows, expected_per_kind=2) == rows
    with pytest.raises(ValueError, match="inventory changed"):
        validate_integration_rows(rows[:-1], expected_per_kind=2)

    environment = tmp_path / ".env.local-archive"
    environment.write_text("ARCHIVE_REPLAY_ENABLED=false\nOTHER=value\n")
    environment.chmod(0o600)
    set_replay_enabled(environment, enabled=True)
    assert environment.read_text() == "ARCHIVE_REPLAY_ENABLED=true\nOTHER=value\n"
    assert environment.stat().st_mode & 0o077 == 0
    assert parse_cutoff("2026-08-21T05:48:57Z").tzinfo is not None
    with pytest.raises(ValueError, match="timezone"):
        parse_cutoff("2026-08-21T05:48:57")


def test_deployer_uses_last_working_vpn_alias_and_explicit_runtime_path() -> None:
    deployer = (REPO_ROOT / "dashboard/chirpstack/deploy_local_archive.sh").read_text()

    assert "IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}" in deployer
    assert "IHV_CHIRPSTACK_SSH_BIND_ADDRESS" in deployer
    assert "remote_path=/opt/homebrew/bin:/usr/local/bin:" in deployer
    assert "IHV_ARCHIVE_REPLAY_ENABLED" in deployer
    assert "dashboard/chirpstack/local_archive" in deployer
    assert "source scripts/failure_logging_asset_paths.sh" in deployer
    assert "done < <(failure_alert_asset_paths)" in deployer
    assert '"${alert_assets[@]}"' in deployer
    for dependency in (
        "dashboard/http_transport.py",
        "dashboard/chirpstack/sensor_telemetry_safety.py",
        "scripts/numeric_values.py",
    ):
        assert dependency in deployer


def test_installer_orders_runtime_cutover_around_a_receipt_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = InstallationPaths(
        compose_dir=tmp_path / "compose",
        repo_root=tmp_path / "repo",
        backup_root=tmp_path / "backups",
    )
    source_files = (
        paths.base_compose,
        paths.chirpstack_config,
        paths.gateway_bridge_config,
        paths.gateway_bridge_basicstation_config,
        paths.mosquitto_config,
        paths.archive_broker_config,
        paths.overlay_source,
    )
    for path in source_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"source={path.name}\n")
    paths.overlay.write_text("prior overlay\n")

    calls: list[tuple[str, ...]] = []
    expected_baseline = {
        "application_receipts": 4,
        "gateway_frames": 5,
        "application_qos0": 0,
        "gateway_qos0": 0,
    }
    summary = {
        **expected_baseline,
        "application_receipts": 5,
        "gateway_frames": 6,
        "configuration_snapshots": 2,
    }

    def run_postgres_sql(
        actual_paths: InstallationPaths,
        database: str,
        sql: str,
    ) -> None:
        assert actual_paths is paths
        assert "chirpstack_integration" in sql
        calls.append(("postgres", database))

    def run_compose(
        actual_paths: InstallationPaths,
        *arguments: str,
        **options: object,
    ) -> None:
        assert actual_paths is paths
        calls.append(("compose", *arguments, repr(options)))

    def verify_qos(
        actual_paths: InstallationPaths,
        *,
        service: str,
        config_path: str,
        client_id: str,
    ) -> None:
        assert actual_paths is paths
        assert config_path.endswith(".toml")
        calls.append(("qos", service, client_id))

    def wait_for_live_receipts(
        actual_paths: InstallationPaths,
        *,
        baseline: dict[str, int],
        timeout_seconds: int,
    ) -> dict[str, int]:
        assert actual_paths is paths
        assert baseline == expected_baseline
        calls.append(("live-receipts", str(timeout_seconds)))
        return summary

    monkeypatch.setattr(archive_install.secrets, "token_hex", lambda _length: "abc123")
    monkeypatch.setattr(
        archive_install,
        "patch_chirpstack_config",
        lambda text: text + "patched chirpstack\n",
    )
    monkeypatch.setattr(
        archive_install,
        "patch_gateway_bridge_config",
        lambda text, *, client_id: text + f"patched {client_id}\n",
    )
    monkeypatch.setattr(
        archive_install,
        "patch_mosquitto_config",
        lambda text: text + "patched mosquitto\n",
    )
    monkeypatch.setattr(installation_runtime, "run_postgres_sql", run_postgres_sql)
    monkeypatch.setattr(installation_runtime, "run_compose", run_compose)
    monkeypatch.setattr(installation_runtime, "verify_gateway_qos_config", verify_qos)
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_mqtt_subscription",
        lambda actual_paths, *, timeout_seconds: calls.append(
            ("subscription", str(timeout_seconds))
        ),
    )
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_mqtt_bridge",
        lambda actual_paths, *, timeout_seconds: calls.append(
            ("bridge", str(timeout_seconds))
        ),
    )

    def read_status(actual_paths: InstallationPaths) -> dict[str, int]:
        assert actual_paths is paths
        calls.append(("baseline",))
        return expected_baseline

    monkeypatch.setattr(installation_runtime, "read_archive_status", read_status)
    monkeypatch.setattr(
        installation_runtime,
        "wait_for_live_receipts",
        wait_for_live_receipts,
    )

    report = archive_install.install(paths)

    assert calls == [
        ("postgres", "postgres"),
        ("postgres", "chirpstack"),
        ("compose", "config", "{'capture_output': True}"),
        ("qos", "chirpstack-gateway-bridge", "ihv-gateway-udp"),
        (
            "qos",
            "chirpstack-gateway-bridge-basicstation",
            "ihv-gateway-basic",
        ),
        (
            "compose",
            "build",
            "chirpstack-local-archive",
            "mosquitto-archive",
            "{}",
        ),
        (
            "compose",
            "stop",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
            "{}",
        ),
        (
            "compose",
            "up",
            "-d",
            "--force-recreate",
            "mosquitto-archive",
            "{}",
        ),
        (
            "compose",
            "up",
            "-d",
            "chirpstack-local-archive",
            "chirpstack-local-replay",
            "{}",
        ),
        ("subscription", "30"),
        ("compose", "up", "-d", "--force-recreate", "mosquitto", "{}"),
        ("bridge", "30"),
        ("baseline",),
        (
            "compose",
            "up",
            "-d",
            "--force-recreate",
            "chirpstack",
            "chirpstack-gateway-bridge",
            "chirpstack-gateway-bridge-basicstation",
            "{}",
        ),
        ("live-receipts", "60"),
    ]
    assert report["summary"] == summary
    assert report["replay_enabled"] is False
    assert report["credentials_in_report"] is False
    assert paths.environment.stat().st_mode & 0o077 == 0
    assert paths.overlay.read_text() == paths.overlay_source.read_text()
    assert Path(report["backup"]).joinpath(paths.overlay.name).read_text() == "prior overlay\n"


def test_live_rollout_report_retains_durability_and_verified_cutover_proof() -> None:
    report = json.loads(
        (
            REPO_ROOT / "dashboard/chirpstack/reconciliation/local-archive-rollout.json"
        ).read_text()
    )

    assert report["credentials_in_report"] is False
    assert report["replay_enabled"] is True
    assert report["external_sink_requests_during_install"] == 0
    assert report["broker_archive_bridge_qos"] == 1
    verification = report["post_deploy_verification"]
    assert verification["delivery_attempts"] == 0
    assert verification["broker_startup_warnings"] == 0
    for proof_name in ("archive_subscriber_restart", "archive_broker_restart"):
        proof = verification[proof_name]
        assert proof["gateway_frames_after"] > proof["gateway_frames_before"]
        assert proof["newest_qos"] == 1
    cutover = report["delivery_cutover"]
    assert cutover["verified_events"] == 335
    assert cutover["verified_deliveries"] == 1005
    assert cutover["direct_integrations_backed_up"] == 33
    assert cutover["direct_integrations_remaining"] == 0


def test_live_sink_parity_report_proves_frozen_and_post_cutover_delivery() -> None:
    report = json.loads(
        (
            REPO_ROOT / "dashboard/chirpstack/reconciliation/local-archive-sink-parity.json"
        ).read_text()
    )

    assert report["credentials_in_report"] is False
    assert report["frozen_audit"]["local_archive_events"] == 335
    for sink in ("thingsboard", "influx_primary", "influx_standby"):
        assert report["frozen_audit"][sink]["missing_packet_identities"] == 0
        assert report["frozen_audit"][sink]["decoded_payload_conflicts"] == 0
    assert report["frozen_audit"]["postgres_http"]["missing_packet_identities"] == 0
    assert report["post_cutover_live_proof"]["f_port"] == 3
    assert report["post_cutover_live_proof"]["external_postgres_exact_match"] is True
    fleet = report["post_cutover_fleet_proof"]
    assert fleet["active_devices"] == 25
    assert fleet["archive_events"] * 3 == fleet["delivery_rows"]
    assert fleet["non_delivered_rows"] == 0
    assert set(fleet["last_device_to_report"]["sink_http_status"]) == {
        "influxdb",
        "postgres_http",
        "thingsboard",
    }


def test_replay_uses_existing_sink_configuration_and_exact_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    assert (
        delivery_sinks.deliver(
            replace(_replay_item(), sink="thingsboard"),
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
        )
        == 204
    )
    assert json.loads(requests[0][1]) == thingsboard_attributes(_replay_item())
    assert json.loads(requests[1][1]) == thingsboard_telemetry(_replay_item())
    assert requests[0][2] == {
        "Content-Type": "application/json",
        "User-Agent": "ihv-chirpstack-local-replay/1",
    }
    assert requests[0][3] == 20
    assert (
        delivery_sinks.deliver(
            replace(_replay_item(), sink="influxdb"),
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
            replace(_replay_item(), sink="postgres_http"),
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
        )
        == 204
    )
    assert json.loads(requests[3][1]) == _event_payload()
    assert requests[3][2] == {
        "Authorization": "Bearer sensor-token",
        "Content-Type": "application/json",
        "User-Agent": "ihv-chirpstack-local-replay/1",
    }


def test_replay_sanitizes_both_rendered_fields_and_exact_postgres_envelope() -> None:
    """Apply one cleaned object to ThingsBoard, InfluxDB, and exact HTTP replay."""

    item = _replay_item()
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


def test_mqtt_settings_require_durable_fixed_client_identity() -> None:
    settings = MqttArchiveSettings.from_env({"ARCHIVE_POSTGRES_DSN": "postgresql://archive"})

    assert settings.client_id == "ihv-local-archive"
    assert settings.topics == (
        "application/+/device/+/event/up",
        "+/gateway/+/event/up",
    )
    with pytest.raises(ValueError, match="1-23"):
        MqttArchiveSettings.from_env(
            {
                "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
                "MQTT_ARCHIVE_CLIENT_ID": "x" * 24,
            }
        )
