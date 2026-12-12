"""Validate ChirpStack MQTT archive dispatch and durable subscriber identity."""

from __future__ import annotations

import json
from typing import Any, cast

import pytest

from sensors.chirpstack.local_archive.mqtt_archive import (
    MqttArchiveSettings,
    archive_message,
)
from tests.support.chirpstack_local_archive_support import APPLICATION_ID, event_payload


class _ArchiveRecorder:
    """Keep application and gateway events apart, with the metadata each received."""

    def __init__(self) -> None:
        self.application: list[object] = []
        self.gateway: list[object] = []

    def record_application_event(self, event: object, **metadata: object) -> None:
        self.application.append((event, metadata))

    def record_gateway_event(self, event: object, **metadata: object) -> None:
        self.gateway.append((event, metadata))


def test_mqtt_archive_dispatches_both_receipt_levels() -> None:
    """Route application and gateway topics to their own recorder, and keep the message ID."""

    recorder = _ArchiveRecorder()
    raw = json.dumps(event_payload()).encode()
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


def test_mqtt_settings_require_durable_fixed_client_identity() -> None:
    """Use one fixed client ID for a durable session, and bound its length to 23."""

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
