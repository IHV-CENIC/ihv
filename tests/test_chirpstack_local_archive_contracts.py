"""Validate the durable ChirpStack archive, delivery, and schema storage contracts."""

from __future__ import annotations

import json

import pytest

from dashboard.chirpstack.local_archive import (
    contracts as archive_contracts,
    cutover as archive_cutover,
    delivery_contracts,
    delivery_repository,
    delivery_sinks,
    integration_repository,
    postgres_connection,
    receipt_repository,
    replay,
    schema as archive_schema,
)
from dashboard.chirpstack.local_archive.contracts import application_event, gateway_event
from dashboard.chirpstack.local_archive.delivery_contracts import (
    device_integrations_from_row,
    integration_snapshots_from_rows,
    replay_item_from_row,
)
from dashboard.chirpstack.local_archive.schema import initialize_archive_schema
from tests.chirpstack_local_archive_support import (
    APPLICATION_ID,
    EVENT_ID,
    REPO_ROOT,
    delivery_row,
    event_payload,
    replay_item,
)


def test_delivery_contract_factories_preserve_exact_and_fallback_payloads() -> None:
    """Keep the exact stored payload, and fall back to millisecond identity without one."""

    exact = replay_item_from_row(
        delivery_row(
            exact_payload=event_payload(),
            exact_time_ns=1_787_205_662_123_456_789,
        ),
        attempt_id=7,
        attempt_count=1,
    )
    fallback = replay_item_from_row(
        delivery_row(exact_payload=None, exact_time_ns=None),
        attempt_id=8,
        attempt_count=2,
    )

    assert exact == replay_item()
    assert exact.event_payload() == event_payload()
    assert fallback.attempt_id == 8
    assert fallback.attempt_count == 2
    assert fallback.event_time_ns == 1_787_205_662_123_456_000
    assert fallback.event_payload()["data"] == "AQID"


def test_delivery_contract_factories_group_and_unwrap_sink_configuration() -> None:
    """Group each device's sink configuration and keep the neighboring surfaces separate."""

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
    """Keep the raw application payload and its nanosecond event time exactly as received."""

    raw = json.dumps(event_payload(), separators=(",", ":")).encode()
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
    """Reject an application event whose topic DevEUI differs from its payload."""

    raw = json.dumps(event_payload()).encode()
    topic = f"application/{APPLICATION_ID}/device/0000000000000000/event/up"

    with pytest.raises(ValueError, match="DevEUI differs"):
        application_event(topic, raw)


def test_gateway_archive_keeps_protobuf_opaque() -> None:
    """Store the gateway frame as raw bytes without decoding its protobuf."""

    raw = b"\x0a\x03\x01\x02\x03"

    event = gateway_event("us915_0/gateway/aabbccddeeff0011/event/up", raw)

    assert event is not None
    assert event.gateway_id == "aabbccddeeff0011"
    assert event.raw_payload == raw


class _SchemaCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)


def test_schema_owns_exact_mqtt_payloads_gateway_frames_and_delivery_attempts() -> None:
    """Create every archive table for raw payloads, gateway frames, and delivery attempts."""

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
