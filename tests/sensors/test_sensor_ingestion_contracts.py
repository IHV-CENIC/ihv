"""Validate sensor-ingestion settings, uplink normalization, and event projections."""

from __future__ import annotations

from dataclasses import replace
from datetime import timezone
from uuid import UUID

from map.postgres.postgres_runtime import PostgresSettings
from ingestion.sensors import (
    backfill_influx as sensor_backfill,
    contracts as sensor_contracts,
)
from ingestion.sensors.contracts import historical_deduplication_id, uplink_from_http_event
from ingestion.sensors.event_records import (
    historical_event_payload,
    project_event,
    project_uplink_event,
)
from common.values.time_helpers import parse_rfc3339_ns
from tests.support.sensor_ingestion_support import ingestion_settings, uplink_payload


def test_runtime_settings_bound_postgres_connection_and_operations() -> None:
    """Bound the Postgres connect, statement, and lock timeouts in the runtime settings."""

    settings = ingestion_settings()

    assert isinstance(settings.postgres, PostgresSettings)
    assert settings.postgres_connect_timeout_seconds == 5
    assert settings.postgres_statement_timeout_ms == 10_000
    assert settings.postgres_lock_timeout_ms == 5_000


def test_rfc3339_parser_preserves_nanosecond_identity() -> None:
    """Keep full nanosecond identity through the shared RFC 3339 parser."""

    observed_at, observed_at_ns = parse_rfc3339_ns("2026-08-20T06:01:02.123456789Z")

    assert observed_at.tzinfo == timezone.utc
    assert observed_at.microsecond == 123456
    assert observed_at_ns == 1_787_205_662_123_456_789
    assert not hasattr(sensor_contracts, "parse_rfc3339_ns")
    assert not hasattr(sensor_contracts, "_text")
    assert not hasattr(sensor_backfill, "_timestamp")


def test_http_uplink_normalization_validates_identity_and_types() -> None:
    """Normalize an HTTP uplink into typed identity, payload bytes, and decoded object."""

    uplink = uplink_from_http_event(uplink_payload())

    assert uplink.deduplication_id == UUID("30270303-19fc-49fc-99a0-0d0d09374a1c")
    assert uplink.dev_eui == "a8404111f05c5ef9"
    assert uplink.data == b"\x01\x02\x03"
    assert uplink.object == {"BatV": 3.42, "temperature": 19.4}
    assert uplink.sources == ("chirpstack_http",)


def test_historical_identity_is_replay_stable() -> None:
    """Give one device and nanosecond the same historical identity on every replay."""

    first = historical_deduplication_id("a8404111f05c5ef9", 123456789)
    second = historical_deduplication_id("a8404111f05c5ef9", 123456789)

    assert first == second
    assert first != historical_deduplication_id("a8404111f05c5ef9", 123456790)


def test_raw_event_projection_is_stable_and_searchable() -> None:
    """Project the same event to the same record, and a changed queue item to another."""

    payload = {
        "time": "2026-08-20T06:01:02.123456789Z",
        "queueItemId": "queue-item-42",
        "deviceInfo": {
            "applicationName": "SDI-12-LS",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "a8404111f05c5ef9",
        },
    }

    projection = project_event("ack", payload)

    assert projection == project_event("ack", payload)
    assert projection != project_event("ack", {**payload, "queueItemId": "queue-item-43"})
    assert projection.observed_at_ns == 1_787_205_662_123_456_789
    assert projection.dev_eui == "a8404111f05c5ef9"
    assert projection.device_name == "SDI-12-LS-US915-1"
    assert projection.application_name == "SDI-12-LS"


def test_historical_event_projection_preserves_replay_fields() -> None:
    """Rebuild a replayable event payload and mark it historical."""

    uplink = replace(uplink_from_http_event(uplink_payload()), raw_event=None)

    assert historical_event_payload(uplink) == {
        "time": "2026-08-20T06:01:02.123456Z",
        "deviceInfo": {
            "applicationName": "SDI-12-LS",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "a8404111f05c5ef9",
        },
        "fCnt": 9921,
        "fPort": 2,
        "object": {"BatV": 3.42, "temperature": 19.4},
        "historical": True,
    }


def test_complete_event_projection_keeps_payload_reference_and_source() -> None:
    """Keep raw event data bound to its derived identity until the transaction writes it."""
    payload = uplink_payload()
    event = project_event("watchdog_heartbeat", payload, source="watchdog")

    assert event.payload is payload
    assert event.event_type == "watchdog_heartbeat"
    assert event.sources == ("watchdog",)
    assert event.event_id == UUID(payload["deduplicationId"])


def test_uplink_event_projection_preserves_raw_and_historical_payload_selection() -> None:
    """Use raw payloads by reference, with the existing empty-or-absent fallback."""
    uplink = uplink_from_http_event(uplink_payload())
    event = project_uplink_event(uplink)
    assert event.payload is uplink.raw_event
    assert event.event_type == "up"
    assert event.sources == uplink.sources
    assert event.event_id == uplink.deduplication_id
    for raw in (None, {}):
        historical = replace(uplink, raw_event=raw, sources=("influxdb",))
        projected = project_uplink_event(historical)
        assert projected.payload == historical_event_payload(historical)
        assert projected.sources == ("influxdb",)
        assert projected.observed_at_ns == historical.observed_at_ns
