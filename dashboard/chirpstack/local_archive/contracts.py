"""Validate archived MQTT topics and preserve exact ChirpStack event identity."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Mapping
from uuid import UUID


_APPLICATION_TOPIC = re.compile(
    r"^application/(?P<application_id>[0-9a-fA-F-]+)/device/"
    r"(?P<dev_eui>[0-9a-fA-F]{16})/event/(?P<event_type>[a-z0-9_-]+)$"
)
_GATEWAY_TOPIC = re.compile(
    r"^(?P<prefix>[^/]+)/gateway/(?P<gateway_id>[0-9a-fA-F]{16})/"
    r"event/(?P<event_type>[a-z0-9_-]+)$"
)
_RFC3339_PATTERN = re.compile(
    r"^(?P<prefix>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<fraction>\d{1,9}))?(?P<zone>Z|[+-]\d{2}:\d{2})$"
)


@dataclass(frozen=True)
class ApplicationEvent:
    """One exact JSON application uplink received from the local MQTT broker."""

    deduplication_id: UUID
    event_time: datetime
    event_time_ns: int
    application_id: UUID
    dev_eui: str
    event_type: str
    topic: str
    payload: Mapping[str, Any]
    raw_payload: bytes
    payload_sha256: str


@dataclass(frozen=True)
class GatewayEvent:
    """One opaque gateway MQTT event, normally a Protobuf uplink frame."""

    topic_prefix: str
    gateway_id: str
    event_type: str
    topic: str
    raw_payload: bytes
    payload_sha256: str


def parse_rfc3339_ns(value: str) -> tuple[datetime, int]:
    """Parse a timezone-qualified RFC 3339 timestamp without losing nanoseconds."""

    match = _RFC3339_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid RFC 3339 timestamp: {value!r}")
    fraction = (match.group("fraction") or "").ljust(9, "0")
    zone = match.group("zone")
    zone_text = "+00:00" if zone == "Z" else zone
    parsed = datetime.fromisoformat(f"{match.group('prefix')}.{fraction[:6]}{zone_text}")
    utc = parsed.astimezone(timezone.utc)
    return utc, int(utc.timestamp()) * 1_000_000_000 + int(fraction)


def application_event(topic: str, raw_payload: bytes) -> ApplicationEvent | None:
    """Return a validated application uplink, or ``None`` for another MQTT topic."""

    topic_match = _APPLICATION_TOPIC.fullmatch(topic)
    if topic_match is None or topic_match.group("event_type") != "up":
        return None
    try:
        payload = json.loads(raw_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("application uplink payload must be UTF-8 JSON") from error
    if not isinstance(payload, Mapping):
        raise ValueError("application uplink payload must be a JSON object")
    device_info = payload.get("deviceInfo")
    if not isinstance(device_info, Mapping):
        raise ValueError("application uplink payload has no deviceInfo object")
    payload_dev_eui = _required_text(device_info.get("devEui"), "deviceInfo.devEui").lower()
    topic_dev_eui = topic_match.group("dev_eui").lower()
    if payload_dev_eui != topic_dev_eui:
        raise ValueError("application uplink DevEUI differs from its MQTT topic")
    payload_application_id = UUID(
        _required_text(device_info.get("applicationId"), "deviceInfo.applicationId")
    )
    topic_application_id = UUID(topic_match.group("application_id"))
    if payload_application_id != topic_application_id:
        raise ValueError("application uplink application ID differs from its MQTT topic")
    event_time, event_time_ns = parse_rfc3339_ns(_required_text(payload.get("time"), "time"))
    return ApplicationEvent(
        deduplication_id=UUID(
            _required_text(payload.get("deduplicationId"), "deduplicationId")
        ),
        event_time=event_time,
        event_time_ns=event_time_ns,
        application_id=payload_application_id,
        dev_eui=payload_dev_eui,
        event_type="up",
        topic=topic,
        payload=dict(payload),
        raw_payload=raw_payload,
        payload_sha256=hashlib.sha256(raw_payload).hexdigest(),
    )


def gateway_event(topic: str, raw_payload: bytes) -> GatewayEvent | None:
    """Return an opaque gateway event, or ``None`` for another MQTT topic."""

    match = _GATEWAY_TOPIC.fullmatch(topic)
    if match is None:
        return None
    return GatewayEvent(
        topic_prefix=match.group("prefix"),
        gateway_id=match.group("gateway_id").lower(),
        event_type=match.group("event_type"),
        topic=topic,
        raw_payload=raw_payload,
        payload_sha256=hashlib.sha256(raw_payload).hexdigest(),
    )


def _required_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


__all__ = [
    "ApplicationEvent",
    "GatewayEvent",
    "application_event",
    "gateway_event",
    "parse_rfc3339_ns",
]
